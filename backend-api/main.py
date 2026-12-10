"""THERMOSENSE REST and WebSocket API."""
from __future__ import annotations

import asyncio
import os
import time
from collections import defaultdict, deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field

app = FastAPI(title="THERMOSENSE API", version="1.0.0", description="Greenhouse telemetry and pump control")
WEB_DIR = Path(__file__).parent / "web"
RATE_LIMIT = int(os.getenv("FLOOD_LIMIT", "30"))
RATE_WINDOW = float(os.getenv("FLOOD_WINDOW_SECONDS", "10"))
_requests: dict[str, deque[float]] = defaultdict(deque)
_lock = asyncio.Lock()
_clients: set[WebSocket] = set()
_telemetry: deque[dict] = deque(maxlen=1000)
_pump_on = False
_command_seq = 0
_started = time.monotonic()
_rejected = 0


class Telemetry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    device_id: str = Field(min_length=1, max_length=64)
    seq: int = Field(ge=0)
    adc_raw: int = Field(ge=0, le=4095)
    soil_mv_avg: int = Field(ge=0, le=3300)
    soil_pct: float = Field(ge=0, le=100)
    temp_c: float = Field(ge=-40, le=80)
    air_hum_pct: float = Field(ge=0, le=100)
    pump_on: bool
    relay_switches: int = Field(ge=0)
    fan_pwm_pct: float = Field(ge=0, le=100)
    ctrl_mode: Literal["HYSTERESIS", "MANUAL"]
    fault: str = Field(max_length=64)


async def check_flood(key: str) -> None:
    """Sliding-window per-device guard; reject bursts with HTTP 429."""
    global _rejected
    now = time.monotonic()
    async with _lock:
        bucket = _requests[key]
        while bucket and now - bucket[0] >= RATE_WINDOW:
            bucket.popleft()
        if len(bucket) >= RATE_LIMIT:
            _rejected += 1
            raise HTTPException(status_code=429, detail={"code": "AUTO_FLOOD_GUARD", "message": "Request rate exceeded", "retry_after_seconds": round(RATE_WINDOW - (now - bucket[0]), 2)})
        bucket.append(now)


async def broadcast(message: dict) -> None:
    stale = []
    for client in tuple(_clients):
        try:
            await client.send_json(message)
        except Exception:
            stale.append(client)
    for client in stale:
        _clients.discard(client)


@app.get("/", include_in_schema=False)
async def dashboard():
    return FileResponse(WEB_DIR / "index.html")


@app.get("/health")
async def health():
    return {"status": "ok", "uptime_seconds": round(time.monotonic() - _started, 2)}


@app.post("/api/v1/telemetry", status_code=201)
async def ingest_telemetry(payload: Telemetry):
    await check_flood(payload.device_id)
    record = payload.model_dump()
    record["received_at"] = datetime.now(timezone.utc).isoformat()
    _telemetry.append(record)
    await broadcast({"type": "telemetry", "data": record})
    return {"status": "created", "device_id": payload.device_id, "seq": payload.seq, "received_at": record["received_at"]}


@app.get("/api/v1/stats")
async def stats():
    return {
        "uptime_seconds": round(time.monotonic() - _started, 2),
        "telemetry_count": len(_telemetry),
        "latest": _telemetry[-1] if _telemetry else None,
        "pump_on": _pump_on,
        "websocket_clients": len(_clients),
        "auto_flood_guard": {"enabled": True, "limit": RATE_LIMIT, "window_seconds": RATE_WINDOW, "rejected_requests": _rejected},
    }


@app.get("/api/v1/telemetry/latest")
async def latest_telemetry():
    if not _telemetry:
        raise HTTPException(status_code=404, detail="No telemetry received")
    return _telemetry[-1]


@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    global _pump_on, _command_seq
    await ws.accept()
    _clients.add(ws)
    await ws.send_json({"type": "connected", "pump_on": _pump_on})
    try:
        while True:
            try:
                message = await ws.receive_json()
            except ValueError:
                await ws.send_json({"type": "error", "detail": "Message must contain valid JSON"})
                continue
            if not isinstance(message, dict) or message.get("action") != "set_pump" or not isinstance(message.get("on"), bool):
                await ws.send_json({"type": "error", "detail": "Expected {action: 'set_pump', on: boolean}"})
                continue
            _command_seq += 1
            _pump_on = message["on"]
            command = {"type": "pump_command", "event": "WS-PUSH", "seq": _command_seq, "pump_on": _pump_on, "source": "dashboard", "sent_at": datetime.now(timezone.utc).isoformat()}
            await broadcast(command)
            await ws.send_json({"type": "ack", "event": "ACK", "seq": _command_seq, "pump_on": _pump_on, "status": "applied"})
    except WebSocketDisconnect:
        pass
    finally:
        _clients.discard(ws)
