"""Edge Gateway & ESP32 Telemetry Simulator for THERMOSENSE (Lab-04).

Menghubungkan perangkat IoT (simulasi atau serial ESP32/Wokwi) ke Backend FastAPI:
1. Membuka koneksi WebSocket ke /ws/device/{device_id} -> HTTP 101 Switching Protocols
2. Mengirim data telemetri Tabel 3.1 berkala via HTTP POST /api/v1/telemetry -> 201 Created
3. Mendengarkan perintah [WS-PUSH] secara instan dari Dashboard Web & membalas ACK
"""

from __future__ import annotations

import argparse
import asyncio
import json
import random
import signal
import sys
from typing import Optional

import httpx
import websockets


DEFAULT_HTTP_BASE = "http://127.0.0.1:8000"
DEFAULT_WS_BASE = "ws://127.0.0.1:8000"
DEVICE_ID = "esp32-kopi-gh01"

MV_DRY = 2650
MV_WET = 1100
HYST_ON = 35.0
HYST_OFF = 60.0


class VirtualGreenhouseDevice:
    """Emulator perilaku fisik ESP32 Greenhouse (Histeresis + PWM + Dinamika Tanah)."""

    def __init__(self, flood_demo: bool = False) -> None:
        self.seq = 0
        self.soil_pct = 32.0 if not flood_demo else 78.0
        self.temp_c = 31.0
        self.air_hum_pct = 68.0
        self.pump_on = True if not flood_demo else True
        self.relay_switches = 1
        self.ctrl_mode = "HYSTERESIS"
        self.fault = "NONE"
        self.flood_demo = flood_demo
        self.manual_lock = False

    def apply_ws_push(self, frame: dict) -> dict:
        """Terapkan perintah [WS-PUSH] dari server dan siapkan frame ACK."""
        prev_pump = self.pump_on
        requested = bool(frame.get("pump_on", False))
        source = frame.get("source", "DASHBOARD_WEB")

        self.pump_on = requested
        if self.pump_on != prev_pump:
            self.relay_switches += 1

        if source == "AUTO_FLOOD_GUARD":
            self.ctrl_mode = "AUTO_FLOOD_GUARD"
            self.fault = "AUTO_FLOOD_GUARD"
            self.manual_lock = False
        else:
            self.ctrl_mode = "MANUAL_ON" if self.pump_on else "MANUAL_OFF"
            self.fault = "NONE"
            self.manual_lock = True

        return {
            "tag": "ACK",
            "type": "ACK",
            "status": "OK",
            "cmd_id": frame.get("cmd_id", ""),
            "device_id": DEVICE_ID,
            "pump_on": self.pump_on,
            "ack_from": f"edge-gateway:{DEVICE_ID}",
            "message": (
                f"[WS-PUSH] + ACK: Edge Gateway mengeksekusi pompa "
                f"{'HIDUP (ON)' if self.pump_on else 'MATI (OFF)'} ({self.ctrl_mode})"
            ),
        }

    def step_and_build_payload(self) -> dict:
        """Hitung siklus sensor berikutnya dan bentuk JSON Tabel 3.1."""
        self.seq += 1

        if self.flood_demo:
            # Simulasi kenaikan cepat melewati batas banjir 80% jika pompa hidup
            if self.pump_on:
                self.soil_pct = min(92.0, self.soil_pct + 3.5)
            else:
                self.soil_pct = max(65.0, self.soil_pct - 2.0)
        else:
            if self.pump_on:
                self.soil_pct = min(85.0, self.soil_pct + 2.5)
            else:
                self.soil_pct = max(22.0, self.soil_pct - 1.5)

            if not self.manual_lock:
                prev = self.pump_on
                if self.soil_pct < HYST_ON:
                    self.pump_on = True
                elif self.soil_pct >= HYST_OFF:
                    self.pump_on = False
                if self.pump_on != prev:
                    self.relay_switches += 1
                    self.ctrl_mode = "HYSTERESIS"

        self.temp_c = round(max(26.0, min(39.0, self.temp_c + random.uniform(-0.4, 0.4))), 1)
        self.air_hum_pct = round(max(45.0, min(90.0, self.air_hum_pct + random.uniform(-0.8, 0.8))), 1)

        soil_mv = int(round(MV_DRY - (self.soil_pct * (MV_DRY - MV_WET) / 100.0)))
        soil_mv = max(MV_WET, min(MV_DRY, soil_mv))
        adc_raw = int(round((soil_mv / 3300.0) * 4095))
        fan_pwm_pct = round(max(0.0, min(100.0, ((self.temp_c - 28.0) / 10.0) * 100.0)), 1)

        return {
            "device_id": DEVICE_ID,
            "seq": self.seq,
            "adc_raw": adc_raw,
            "soil_mv_avg": soil_mv,
            "soil_pct": round(self.soil_pct, 1),
            "temp_c": self.temp_c,
            "air_hum_pct": self.air_hum_pct,
            "pump_on": self.pump_on,
            "relay_switches": self.relay_switches,
            "fan_pwm_pct": fan_pwm_pct,
            "ctrl_mode": self.ctrl_mode,
            "fault": self.fault,
        }


async def ws_listener_loop(
    ws_url: str,
    device: VirtualGreenhouseDevice,
    stop_event: asyncio.Event,
) -> None:
    """Mendengarkan [WS-PUSH] dari backend dan segera mengirim ACK."""
    while not stop_event.is_set():
        try:
            async with websockets.connect(ws_url) as ws:
                print(f"[WS-DEVICE] Terhubung ke {ws_url} (HTTP 101 Switching Protocols)")
                while not stop_event.is_set():
                    raw = await ws.recv()
                    frame = json.loads(raw)
                    if frame.get("type") == "WS_PUSH" or frame.get("tag") == "[WS-PUSH]":
                        print(f"[WS-DEVICE] Menerima {frame.get('tag')} -> pump_on={frame.get('pump_on')} ({frame.get('source')})")
                        ack = device.apply_ws_push(frame)
                        await ws.send(json.dumps(ack))
                        print(f"[WS-DEVICE] Mengirim ACK ke server: {ack['message']}")
        except Exception as exc:
            if stop_event.is_set():
                break
            print(f"[WS-DEVICE] Koneksi ulang dalam 2s ({exc})")
            await asyncio.sleep(2.0)


async def telemetry_post_loop(
    http_url: str,
    device: VirtualGreenhouseDevice,
    interval: float,
    stop_event: asyncio.Event,
) -> None:
    """Mengirim payload JSON Tabel 3.1 via HTTP POST ke FastAPI."""
    async with httpx.AsyncClient(timeout=5.0) as client:
        while not stop_event.is_set():
            payload = device.step_and_build_payload()
            try:
                resp = await client.post(http_url, json=payload)
                body = resp.json()
                guard_flag = body.get("auto_flood_guard_triggered", False)
                print(
                    f"[HTTP POST] seq={payload['seq']} status={resp.status_code} "
                    f"soil={payload['soil_pct']}% temp={payload['temp_c']}C "
                    f"pump={payload['pump_on']} flood_guard={guard_flag}"
                )
            except Exception as exc:
                print(f"[HTTP POST] Gagal kirim ke {http_url}: {exc}")

            try:
                await asyncio.wait_for(stop_event.wait(), timeout=interval)
            except asyncio.TimeoutError:
                pass


async def run_gateway(http_base: str, ws_base: str, interval: float, flood_demo: bool) -> None:
    device = VirtualGreenhouseDevice(flood_demo=flood_demo)
    stop_event = asyncio.Event()

    def _handle_sig(*_args: object) -> None:
        stop_event.set()

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            signal.signal(sig, _handle_sig)
        except (ValueError, OSError):
            pass

    ws_url = f"{ws_base.rstrip('/')}/ws/device/{DEVICE_ID}"
    http_url = f"{http_base.rstrip('/')}/api/v1/telemetry"

    print("=== THERMOSENSE Edge Gateway Simulator ===")
    print(f"Target HTTP POST : {http_url}")
    print(f"Target WebSocket : {ws_url}")
    print(f"Mode Demo Banjir : {'AKTIF (uji C6 Auto-Flood Guard)' if flood_demo else 'Normal Histeresis'}")

    await asyncio.gather(
        ws_listener_loop(ws_url, device, stop_event),
        telemetry_post_loop(http_url, device, interval, stop_event),
    )


def parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="THERMOSENSE Edge Gateway Simulator")
    parser.add_argument("--http", default=DEFAULT_HTTP_BASE, help="Base URL FastAPI HTTP")
    parser.add_argument("--ws", default=DEFAULT_WS_BASE, help="Base URL FastAPI WebSocket")
    parser.add_argument("--interval", type=float, default=2.0, help="Interval kirim telemetri (detik)")
    parser.add_argument(
        "--flood-demo",
        action="store_true",
        help="Simulasikan kenaikan kelembapan melewati 80%% untuk menguji C6 Auto-Flood Guard",
    )
    return parser.parse_args(argv)


if __name__ == "__main__":
    args = parse_args(sys.argv[1:])
    try:
        asyncio.run(run_gateway(args.http, args.ws, args.interval, args.flood_demo))
    except KeyboardInterrupt:
        print("\n[EDGE-GATEWAY] Dihentikan oleh pengguna.")
