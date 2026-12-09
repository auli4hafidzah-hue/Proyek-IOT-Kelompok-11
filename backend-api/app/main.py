"""FastAPI Backend Server for THERMOSENSE (Lab-04: REST + Pydantic + WebSocket + C6)."""

from __future__ import annotations

from pathlib import Path
from typing import List

from fastapi import FastAPI, Query, WebSocket, WebSocketDisconnect, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .schemas import (
    AutoFloodGuardStatus,
    PumpCommandIn,
    StatsOut,
    TelemetryIn,
    TelemetryOut,
    TelemetryRecord,
)
from .state import GreenhouseStateManager, now_utc


BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = BASE_DIR / "static"

app = FastAPI(
    title="THERMOSENSE IoT Backend API — Kelompok 11",
    description=(
        "REST API & WebSocket Real-Time Gateway untuk Monitoring & Kendali Greenhouse Kopi ESP32.\n\n"
        "Fitur Utama:\n"
        "- `POST /api/v1/telemetry` (Validasi Pydantic -> 201 Created / 422 Invalid)\n"
        "- `WS /ws/dashboard` & `WS /ws/device/{device_id}` (HTTP 101 Switching Protocols + `[WS-PUSH]` + `ACK`)\n"
        "- Fitur C6: `GET /api/v1/stats` & `Auto-Flood Guard`"
    ),
    version="1.4.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

state = GreenhouseStateManager()


def create_fresh_state() -> GreenhouseStateManager:
    """Helper untuk mereset state global saat pengujian unit."""
    global state
    state = GreenhouseStateManager()
    return state


@app.get("/", include_in_schema=False)
async def serve_dashboard() -> FileResponse:
    """Sajikan Dashboard Web Real-Time berbasis WebSocket tanpa polling."""
    index_path = STATIC_DIR / "index.html"
    if not index_path.exists():
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"detail": "Dashboard static/index.html belum tersedia."},
        )  # type: ignore[return-value]
    return FileResponse(index_path)


@app.get("/health", tags=["System"])
async def health_check() -> dict:
    return {
        "status": "ok",
        "service": "THERMOSENSE FastAPI Backend",
        "ws_dashboards": len(state.dashboard_sockets),
        "ws_devices": state.active_device_count(),
    }


@app.post(
    "/api/v1/telemetry",
    response_model=TelemetryOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Telemetry"],
    summary="Terima data telemetri sensor ESP32 (201 Valid / 422 Invalid Pydantic)",
)
async def ingest_telemetry(payload: TelemetryIn) -> TelemetryOut:
    """Validasi payload telemetri Tabel 3.1 dengan Pydantic, jalankan Auto-Flood Guard, lalu push ke WebSocket."""
    record, guard_triggered_now, guard_message = state.ingest_telemetry(payload)

    # Broadcast update Tabel 3.1 ke semua dashboard WebSocket secara instan
    ws_frame = state.build_telemetry_ws_frame(
        record=record,
        guard_triggered=guard_triggered_now,
        guard_message=guard_message,
    )
    await state.broadcast_dashboards(ws_frame)

    # Jika Auto-Flood Guard C6 aktif saat pompa menyala -> kirim [WS-PUSH] putus pompa paksa!
    if guard_triggered_now:
        await state.dispatch_pump_ws_push(
            device_id=payload.device_id,
            requested_pump_on=False,
            source="AUTO_FLOOD_GUARD",
        )

    return TelemetryOut(
        status="created",
        id=record.id,
        received_at=record.received_at,
        data=payload,
        auto_flood_guard_triggered=guard_triggered_now,
        recommended_pump_on=state.current_pump_on,
        guard_message=guard_message,
    )


@app.get(
    "/api/v1/telemetry",
    response_model=List[TelemetryRecord],
    tags=["Telemetry"],
    summary="Ambil riwayat telemetri terbaru",
)
async def list_telemetry(limit: int = Query(default=30, ge=1, le=500)) -> List[TelemetryRecord]:
    items = list(state.history)
    return items[-limit:]


@app.get(
    "/api/v1/stats",
    response_model=StatsOut,
    tags=["C6 Analytics & Safety"],
    summary="[Fitur C6] Statistik Agregasi Real-Time & Status Auto-Flood Guard",
)
async def get_stats() -> StatsOut:
    """Mengembalikan ringkasan Min/Max/Avg telemetri, metrik WebSocket, dan status Auto-Flood Guard."""
    return state.build_stats()


@app.post(
    "/api/v1/pump",
    tags=["Actuator Control"],
    summary="Kirim perintah kendali pompa (memicu [WS-PUSH] + ACK)",
)
async def control_pump_rest(cmd: PumpCommandIn) -> dict:
    result = await state.dispatch_pump_ws_push(
        device_id=cmd.device_id,
        requested_pump_on=cmd.pump_on,
        source=cmd.source,
    )
    return {
        "status": "dispatched",
        "device_id": cmd.device_id,
        "current_pump_on": state.current_pump_on,
        "auto_flood_guard": state.flood_guard.model_dump(mode="json"),
        **result,
    }


@app.post(
    "/api/v1/flood-guard/reset",
    response_model=AutoFloodGuardStatus,
    tags=["C6 Analytics & Safety"],
    summary="[Fitur C6] Reset penguncian Auto-Flood Guard",
)
async def reset_flood_guard() -> AutoFloodGuardStatus:
    guard = state.reset_flood_guard()
    await state.broadcast_dashboards(
        {
            "type": "FLOOD_GUARD_RESET",
            "auto_flood_guard": guard.model_dump(mode="json"),
            "stats": state.build_stats().model_dump(mode="json"),
            "timestamp": now_utc().isoformat(),
            "message": "Auto-Flood Guard di-reset oleh operator.",
        }
    )
    return guard


@app.websocket("/ws/dashboard")
async def websocket_dashboard(websocket: WebSocket) -> None:
    """Kanal WebSocket dua arah untuk Dashboard Web (tanpa polling ulang)."""
    await state.connect_dashboard(websocket)
    try:
        latest = state.history[-1] if state.history else None
        snapshot = {
            "type": "SNAPSHOT",
            "tabel_3_1": (
                state.build_telemetry_ws_frame(latest)["tabel_3_1"]
                if latest
                else None
            ),
            "stats": state.build_stats().model_dump(mode="json"),
            "timestamp": now_utc().isoformat(),
            "message": "Terhubung ke FastAPI WebSocket (HTTP 101 Switching Protocols).",
        }
        await websocket.send_json(snapshot)

        while True:
            msg = await websocket.receive_json()
            msg_type = str(msg.get("type", "")).upper()

            if msg_type == "PUMP_CONTROL":
                device_id = str(msg.get("device_id", "esp32-kopi-gh01"))
                pump_on = bool(msg.get("pump_on", False))
                cmd_id = msg.get("cmd_id")
                await state.dispatch_pump_ws_push(
                    device_id=device_id,
                    requested_pump_on=pump_on,
                    source="DASHBOARD_WEB",
                    cmd_id=cmd_id,
                )
            elif msg_type == "RESET_FLOOD_GUARD":
                guard = state.reset_flood_guard()
                await state.broadcast_dashboards(
                    {
                        "type": "FLOOD_GUARD_RESET",
                        "auto_flood_guard": guard.model_dump(mode="json"),
                        "stats": state.build_stats().model_dump(mode="json"),
                        "timestamp": now_utc().isoformat(),
                        "message": "Auto-Flood Guard di-reset dari Dashboard Web.",
                    }
                )
            elif msg_type == "PING":
                await websocket.send_json({"type": "PONG", "timestamp": now_utc().isoformat()})
    except WebSocketDisconnect:
        state.disconnect_dashboard(websocket)


@app.websocket("/ws/device/{device_id}")
async def websocket_device(websocket: WebSocket, device_id: str) -> None:
    """Kanal WebSocket untuk Edge Gateway / ESP32 menerima [WS-PUSH] dan mengirim ACK."""
    await state.connect_device(device_id, websocket)
    await state.broadcast_dashboards(
        {
            "type": "DEVICE_STATUS",
            "device_id": device_id,
            "connected": True,
            "active_ws_devices": state.active_device_count(),
            "timestamp": now_utc().isoformat(),
        }
    )
    try:
        while True:
            data = await websocket.receive_json()
            msg_type = str(data.get("type", "")).upper()
            if msg_type == "ACK" or data.get("tag") == "ACK":
                await state.handle_device_ack(device_id, data)
            elif msg_type == "PING":
                await websocket.send_json({"type": "PONG", "timestamp": now_utc().isoformat()})
    except WebSocketDisconnect:
        state.disconnect_device(device_id, websocket)
        await state.broadcast_dashboards(
            {
                "type": "DEVICE_STATUS",
                "device_id": device_id,
                "connected": False,
                "active_ws_devices": state.active_device_count(),
                "timestamp": now_utc().isoformat(),
            }
        )
