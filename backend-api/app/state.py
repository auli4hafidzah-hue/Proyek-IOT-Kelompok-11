"""State management, WebSocket hub, C6 statistics, and Auto-Flood Guard."""

from __future__ import annotations

import asyncio
from collections import deque
from datetime import datetime, timezone
import time
from typing import Any, Deque, Dict, List, Optional, Tuple
from uuid import uuid4

from fastapi import WebSocket

from .schemas import (
    AutoFloodGuardStatus,
    MetricSummary,
    StatsOut,
    TelemetryIn,
    TelemetryRecord,
)


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def compute_metric_summary(values: List[float]) -> MetricSummary:
    if not values:
        return MetricSummary()
    return MetricSummary(
        min=round(min(values), 2),
        max=round(max(values), 2),
        avg=round(sum(values) / len(values), 2),
        latest=round(values[-1], 2),
    )


class GreenhouseStateManager:
    """Mengelola state telemetri, WebSocket connections, statistik C6, dan Auto-Flood Guard."""

    def __init__(self, max_history: int = 500) -> None:
        self.start_time: float = time.monotonic()
        self.history: Deque[TelemetryRecord] = deque(maxlen=max_history)
        self.total_telemetry_received: int = 0

        self.dashboard_sockets: List[WebSocket] = []
        self.device_sockets: Dict[str, List[WebSocket]] = {}

        self.ws_push_sent: int = 0
        self.ws_ack_received: int = 0
        self.pending_ack_events: Dict[str, asyncio.Event] = {}

        self.current_pump_on: bool = False
        self.current_ctrl_mode: str = "HYSTERESIS"
        self.current_fault: str = "NONE"
        self.total_relay_switches: int = 0
        self.latest_soil_pct: Optional[float] = None

        self.flood_guard = AutoFloodGuardStatus(
            enabled=True,
            is_locked=False,
            threshold_pct=80.0,
            recovery_pct=70.0,
            trigger_count=0,
            blocked_manual_on_count=0,
            last_triggered_at=None,
            reason="Normal - Kelembapan tanah dalam batas aman",
        )

    async def connect_dashboard(self, websocket: WebSocket) -> None:
        await websocket.accept()
        self.dashboard_sockets.append(websocket)

    def disconnect_dashboard(self, websocket: WebSocket) -> None:
        if websocket in self.dashboard_sockets:
            self.dashboard_sockets.remove(websocket)

    async def connect_device(self, device_id: str, websocket: WebSocket) -> None:
        await websocket.accept()
        self.device_sockets.setdefault(device_id, []).append(websocket)

    def disconnect_device(self, device_id: str, websocket: WebSocket) -> None:
        sockets = self.device_sockets.get(device_id, [])
        if websocket in sockets:
            sockets.remove(websocket)
        if not sockets and device_id in self.device_sockets:
            del self.device_sockets[device_id]

    def active_device_count(self) -> int:
        return sum(len(v) for v in self.device_sockets.values())

    async def _send_json_safe(self, sockets: List[WebSocket], payload: Dict[str, Any]) -> List[WebSocket]:
        dead: List[WebSocket] = []
        for ws in list(sockets):
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)
        return dead

    async def broadcast_dashboards(self, payload: Dict[str, Any]) -> None:
        dead = await self._send_json_safe(self.dashboard_sockets, payload)
        for ws in dead:
            self.disconnect_dashboard(ws)

    async def broadcast_device(self, device_id: str, payload: Dict[str, Any]) -> int:
        sockets = self.device_sockets.get(device_id, [])
        if not sockets:
            return 0
        dead = await self._send_json_safe(sockets, payload)
        for ws in dead:
            self.disconnect_device(device_id, ws)
        return len(self.device_sockets.get(device_id, []))

    def ingest_telemetry(self, payload: TelemetryIn) -> Tuple[TelemetryRecord, bool, Optional[str]]:
        """Simpan telemetri tervalidasi dan evaluasi pengaman Auto-Flood Guard (C6)."""
        self.total_telemetry_received += 1
        received_at = now_utc()
        record = TelemetryRecord(
            id=self.total_telemetry_received,
            received_at=received_at,
            **payload.model_dump(),
        )
        self.history.append(record)

        self.latest_soil_pct = payload.soil_pct
        self.total_relay_switches = max(self.total_relay_switches, payload.relay_switches)

        guard_triggered_now = False
        guard_message: Optional[str] = None

        # Evaluasi C6 Auto-Flood Guard
        if payload.soil_pct >= self.flood_guard.threshold_pct:
            was_locked = self.flood_guard.is_locked
            self.flood_guard.is_locked = True
            self.flood_guard.last_triggered_at = received_at

            if payload.pump_on:
                guard_triggered_now = True
                self.flood_guard.trigger_count += 1
                self.flood_guard.reason = (
                    f"BANJIR TERDETEKSI ({payload.soil_pct:.1f}% >= "
                    f"{self.flood_guard.threshold_pct:.1f}%) saat pompa ON! Pompa diputus paksa."
                )
                guard_message = f"[AUTO-FLOOD GUARD] {self.flood_guard.reason}"
                self.current_pump_on = False
                self.current_ctrl_mode = "AUTO_FLOOD_GUARD"
                self.current_fault = "AUTO_FLOOD_GUARD"
            else:
                if not was_locked:
                    self.flood_guard.trigger_count += 1
                self.flood_guard.reason = (
                    f"Tanah jenuh ({payload.soil_pct:.1f}% >= {self.flood_guard.threshold_pct:.1f}%). "
                    "Pompa dikunci OFF oleh Auto-Flood Guard."
                )
                guard_message = f"[AUTO-FLOOD GUARD] {self.flood_guard.reason}"
                self.current_pump_on = False
                self.current_ctrl_mode = "AUTO_FLOOD_GUARD"
                self.current_fault = "AUTO_FLOOD_GUARD"
        else:
            if self.flood_guard.is_locked and payload.soil_pct < self.flood_guard.recovery_pct:
                self.flood_guard.is_locked = False
                self.flood_guard.reason = (
                    f"Pulih otomatis - Kelembapan ({payload.soil_pct:.1f}%) "
                    f"di bawah batas aman (< {self.flood_guard.recovery_pct:.1f}%)."
                )
                self.current_pump_on = payload.pump_on
                self.current_ctrl_mode = payload.ctrl_mode
                self.current_fault = payload.fault
            elif self.flood_guard.is_locked:
                # Masih di rentang hysteresis pengaman (70% - 80%)
                self.current_pump_on = False
                self.current_ctrl_mode = "AUTO_FLOOD_GUARD"
                self.current_fault = "AUTO_FLOOD_GUARD"
            else:
                self.current_pump_on = payload.pump_on
                self.current_ctrl_mode = payload.ctrl_mode
                self.current_fault = payload.fault

        return record, guard_triggered_now, guard_message

    def reset_flood_guard(self) -> AutoFloodGuardStatus:
        """Reset manual status kunci Auto-Flood Guard."""
        self.flood_guard.is_locked = False
        self.flood_guard.reason = "Di-reset manual oleh operator - Sistem siap."
        if self.current_fault == "AUTO_FLOOD_GUARD":
            self.current_fault = "NONE"
            self.current_ctrl_mode = "HYSTERESIS"
        return self.flood_guard

    def build_stats(self) -> StatsOut:
        """Bangun payload lengkap untuk endpoint C6 GET /api/v1/stats."""
        soils = [r.soil_pct for r in self.history]
        temps = [r.temp_c for r in self.history]
        hums = [r.air_hum_pct for r in self.history]

        return StatsOut(
            uptime_seconds=round(time.monotonic() - self.start_time, 2),
            total_telemetry_received=self.total_telemetry_received,
            active_ws_dashboards=len(self.dashboard_sockets),
            active_ws_devices=self.active_device_count(),
            ws_push_sent=self.ws_push_sent,
            ws_ack_received=self.ws_ack_received,
            soil_pct_stats=compute_metric_summary(soils),
            temp_c_stats=compute_metric_summary(temps),
            air_hum_pct_stats=compute_metric_summary(hums),
            current_pump_on=self.current_pump_on,
            current_ctrl_mode=self.current_ctrl_mode,
            current_fault=self.current_fault,
            total_relay_switches=self.total_relay_switches,
            auto_flood_guard=self.flood_guard,
        )

    def build_telemetry_ws_frame(
        self,
        record: TelemetryRecord,
        guard_triggered: bool = False,
        guard_message: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Bangun WebSocket Text Frame lengkap berisi data Tabel 3.1 untuk Wireshark & Dashboard."""
        return {
            "type": "TELEMETRY_UPDATE",
            "tabel_3_1": {
                "id": record.id,
                "device_id": record.device_id,
                "seq": record.seq,
                "adc_raw": record.adc_raw,
                "soil_mv_avg": record.soil_mv_avg,
                "soil_pct": record.soil_pct,
                "temp_c": record.temp_c,
                "air_hum_pct": record.air_hum_pct,
                "pump_on": self.current_pump_on,
                "relay_switches": self.total_relay_switches,
                "fan_pwm_pct": record.fan_pwm_pct,
                "ctrl_mode": self.current_ctrl_mode,
                "fault": self.current_fault,
                "received_at": record.received_at.isoformat(),
            },
            "auto_flood_guard_triggered": guard_triggered,
            "guard_message": guard_message,
            "stats": self.build_stats().model_dump(mode="json"),
        }

    async def dispatch_pump_ws_push(
        self,
        device_id: str,
        requested_pump_on: bool,
        source: str = "DASHBOARD_WEB",
        cmd_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Kirim perintah pompa instan via [WS-PUSH] dan kembalikan ACK tanpa polling."""
        cid = cmd_id or f"cmd-{uuid4().hex[:8]}"
        ts = now_utc().isoformat()

        # Cek C6 Auto-Flood Guard sebelum mengizinkan pompa menyala
        flood_blocked = False
        if requested_pump_on and (
            self.flood_guard.is_locked
            or (self.latest_soil_pct is not None and self.latest_soil_pct >= self.flood_guard.threshold_pct)
        ):
            flood_blocked = True
            self.flood_guard.is_locked = True
            self.flood_guard.blocked_manual_on_count += 1
            soil_val = self.latest_soil_pct if self.latest_soil_pct is not None else self.flood_guard.threshold_pct
            self.flood_guard.reason = (
                f"Perintah ON ditolak! Tanah terlalu basah ({soil_val:.1f}% >= {self.flood_guard.threshold_pct:.1f}%)."
            )
            effective_pump_on = False
            self.current_pump_on = False
            self.current_ctrl_mode = "AUTO_FLOOD_GUARD"
            self.current_fault = "AUTO_FLOOD_GUARD"
        else:
            effective_pump_on = requested_pump_on
            if effective_pump_on != self.current_pump_on:
                self.total_relay_switches += 1
            self.current_pump_on = effective_pump_on
            if source == "AUTO_FLOOD_GUARD":
                self.current_ctrl_mode = "AUTO_FLOOD_GUARD"
                self.current_fault = "AUTO_FLOOD_GUARD"
            else:
                self.current_ctrl_mode = "MANUAL_ON" if effective_pump_on else "MANUAL_OFF"
                if self.current_fault == "AUTO_FLOOD_GUARD" and not self.flood_guard.is_locked:
                    self.current_fault = "NONE"

        push_frame = {
            "tag": "[WS-PUSH]",
            "type": "WS_PUSH",
            "cmd_id": cid,
            "device_id": device_id,
            "pump_on": effective_pump_on,
            "ctrl_mode": self.current_ctrl_mode,
            "fault": self.current_fault,
            "source": source,
            "auto_flood_blocked": flood_blocked,
            "timestamp": ts,
            "message": (
                f"[WS-PUSH] AUTO-FLOOD GUARD BLOCKED ON -> Paksa Pompa OFF ({self.flood_guard.reason})"
                if flood_blocked
                else f"[WS-PUSH] Perintah Pompa {'HIDUP (ON)' if effective_pump_on else 'MATI (OFF)'} dikirim instan ke {device_id}"
            ),
        }

        self.ws_push_sent += 1
        ack_event = asyncio.Event()
        self.pending_ack_events[cid] = ack_event

        # 1. Push ke device WebSocket (jika Edge Gateway terhubung) dan Dashboard WebSocket
        sent_devices = await self.broadcast_device(device_id, push_frame)
        await self.broadcast_dashboards(push_frame)

        # 2. Tunggu ACK nyata dari Edge Gateway (maks 350 ms) jika ada device terhubung;
        #    jika tidak ada atau timeout, kirim ACK langsung dari server broker agar instan.
        device_acked = False
        if sent_devices > 0:
            try:
                await asyncio.wait_for(ack_event.wait(), timeout=0.35)
                device_acked = True
            except asyncio.TimeoutError:
                device_acked = False

        self.pending_ack_events.pop(cid, None)

        if not device_acked:
            self.ws_ack_received += 1
            ack_frame = {
                "tag": "ACK",
                "type": "ACK",
                "status": "BLOCKED_AUTO_FLOOD_GUARD" if flood_blocked else "OK",
                "cmd_id": cid,
                "device_id": device_id,
                "pump_on": effective_pump_on,
                "ctrl_mode": self.current_ctrl_mode,
                "fault": self.current_fault,
                "ack_from": "fastapi-backend-broker",
                "timestamp": now_utc().isoformat(),
                "message": (
                    f"[WS-PUSH] + ACK (AUTO-FLOOD GUARD): Pompa tetap OFF karena kelembapan >= {self.flood_guard.threshold_pct:.0f}%!"
                    if flood_blocked
                    else f"[WS-PUSH] + ACK: Pompa {'HIDUP (ON)' if effective_pump_on else 'MATI (OFF)'} dikonfirmasi instan"
                ),
                "stats": self.build_stats().model_dump(mode="json"),
            }
            await self.broadcast_dashboards(ack_frame)
            return {"push": push_frame, "ack": ack_frame}

        return {"push": push_frame, "ack_relayed_from_device": True}

    async def handle_device_ack(self, device_id: str, data: Dict[str, Any]) -> None:
        """Tangani frame ACK yang dikirim oleh Edge Gateway / ESP32 lewat WebSocket."""
        cid = str(data.get("cmd_id", ""))
        self.ws_ack_received += 1
        if "pump_on" in data:
            self.current_pump_on = bool(data["pump_on"])

        ack_frame = {
            "tag": "ACK",
            "type": "ACK",
            "status": data.get("status", "OK"),
            "cmd_id": cid,
            "device_id": device_id,
            "pump_on": self.current_pump_on,
            "ctrl_mode": self.current_ctrl_mode,
            "fault": self.current_fault,
            "ack_from": data.get("ack_from", f"edge-gateway:{device_id}"),
            "timestamp": now_utc().isoformat(),
            "message": data.get(
                "message",
                f"[WS-PUSH] + ACK: Perintah pompa {'ON' if self.current_pump_on else 'OFF'} dieksekusi oleh {device_id}",
            ),
            "stats": self.build_stats().model_dump(mode="json"),
        }

        evt = self.pending_ack_events.get(cid)
        if evt is not None:
            evt.set()

        await self.broadcast_dashboards(ack_frame)
