"""Automated tests covering Lab-04 rubric: 201/422 Pydantic, WebSocket [WS-PUSH]+ACK, and C6 stats/Auto-Flood Guard."""

from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.main import app, create_fresh_state


def valid_payload(**overrides):
    base = {
        "device_id": "esp32-kopi-gh01",
        "seq": 1,
        "adc_raw": 2325,
        "soil_mv_avg": 1875,
        "soil_pct": 45.0,
        "temp_c": 31.5,
        "air_hum_pct": 68.0,
        "pump_on": False,
        "relay_switches": 1,
        "fan_pwm_pct": 35.0,
        "ctrl_mode": "HYSTERESIS",
        "fault": "NONE",
    }
    base.update(overrides)
    return base


def test_telemetry_201_valid_and_422_invalid_pydantic():
    create_fresh_state()
    client = TestClient(app)

    # 1. Valid payload -> 201 Created
    resp_ok = client.post("/api/v1/telemetry", json=valid_payload())
    assert resp_ok.status_code == 201
    body = resp_ok.json()
    assert body["status"] == "created"
    assert body["data"]["soil_pct"] == 45.0
    assert body["auto_flood_guard_triggered"] is False

    # 2. Invalid soil_pct (> 100) -> 422 Unprocessable Entity
    resp_bad_soil = client.post("/api/v1/telemetry", json=valid_payload(soil_pct=150.0))
    assert resp_bad_soil.status_code == 422

    # 3. Invalid temp_c (> 85) -> 422 Unprocessable Entity
    resp_bad_temp = client.post("/api/v1/telemetry", json=valid_payload(temp_c=120.0))
    assert resp_bad_temp.status_code == 422

    # 4. Missing required field -> 422 Unprocessable Entity
    payload_missing = valid_payload()
    del payload_missing["soil_pct"]
    resp_missing = client.post("/api/v1/telemetry", json=payload_missing)
    assert resp_missing.status_code == 422


def test_websocket_dashboard_ws_push_and_ack_without_polling():
    create_fresh_state()
    client = TestClient(app)

    with client.websocket_connect("/ws/dashboard") as ws_dash:
        snapshot = ws_dash.receive_json()
        assert snapshot["type"] == "SNAPSHOT"

        # Kirim telemetri HTTP POST -> harus langsung dipush ke dashboard dengan data Tabel 3.1
        post_resp = client.post("/api/v1/telemetry", json=valid_payload(seq=7, soil_pct=30.0, pump_on=True))
        assert post_resp.status_code == 201

        ws_update = ws_dash.receive_json()
        assert ws_update["type"] == "TELEMETRY_UPDATE"
        assert ws_update["tabel_3_1"]["seq"] == 7
        assert ws_update["tabel_3_1"]["adc_raw"] == 2325
        assert ws_update["tabel_3_1"]["soil_mv_avg"] == 1875
        assert ws_update["tabel_3_1"]["soil_pct"] == 30.0

        # Klik tombol pompa dari Dashboard Web -> memicu [WS-PUSH] + ACK instan
        ws_dash.send_json({
            "type": "PUMP_CONTROL",
            "cmd_id": "cmd-test-01",
            "device_id": "esp32-kopi-gh01",
            "pump_on": True,
        })

        push_msg = ws_dash.receive_json()
        assert push_msg["tag"] == "[WS-PUSH]"
        assert push_msg["type"] == "WS_PUSH"
        assert push_msg["cmd_id"] == "cmd-test-01"
        assert push_msg["pump_on"] is True

        ack_msg = ws_dash.receive_json()
        assert ack_msg["tag"] == "ACK"
        assert ack_msg["type"] == "ACK"
        assert ack_msg["status"] == "OK"
        assert ack_msg["cmd_id"] == "cmd-test-01"


def test_websocket_device_relay_ws_push_and_ack():
    create_fresh_state()
    client = TestClient(app)

    with client.websocket_connect("/ws/dashboard") as ws_dash:
        assert ws_dash.receive_json()["type"] == "SNAPSHOT"

        with client.websocket_connect("/ws/device/esp32-kopi-gh01") as ws_dev:
            dev_status = ws_dash.receive_json()
            assert dev_status["type"] == "DEVICE_STATUS"
            assert dev_status["connected"] is True

            ws_dash.send_json({
                "type": "PUMP_CONTROL",
                "cmd_id": "cmd-dev-01",
                "device_id": "esp32-kopi-gh01",
                "pump_on": True,
            })

            # Device menerima [WS-PUSH] dan membalas ACK
            dev_push = ws_dev.receive_json()
            assert dev_push["tag"] == "[WS-PUSH]"
            assert dev_push["cmd_id"] == "cmd-dev-01"

            ws_dev.send_json({
                "tag": "ACK",
                "type": "ACK",
                "status": "OK",
                "cmd_id": "cmd-dev-01",
                "pump_on": True,
                "ack_from": "edge-gateway:esp32-kopi-gh01",
            })

            dash_push = ws_dash.receive_json()
            dash_ack = ws_dash.receive_json()
            assert dash_push["tag"] == "[WS-PUSH]"
            assert dash_ack["tag"] == "ACK"
            assert dash_ack["ack_from"] == "edge-gateway:esp32-kopi-gh01"


def test_c6_stats_and_auto_flood_guard():
    create_fresh_state()
    client = TestClient(app)

    # Kirim 2 paket normal + 1 paket kondisi banjir (>= 80% dengan pompa ON)
    assert client.post("/api/v1/telemetry", json=valid_payload(seq=1, soil_pct=30.0, temp_c=28.0)).status_code == 201
    assert client.post("/api/v1/telemetry", json=valid_payload(seq=2, soil_pct=50.0, temp_c=32.0)).status_code == 201

    flood_resp = client.post(
        "/api/v1/telemetry",
        json=valid_payload(seq=3, soil_pct=85.0, temp_c=30.0, pump_on=True),
    )
    assert flood_resp.status_code == 201
    flood_body = flood_resp.json()
    assert flood_body["auto_flood_guard_triggered"] is True
    assert flood_body["recommended_pump_on"] is False
    assert "AUTO-FLOOD GUARD" in flood_body["guard_message"]

    # Uji blokir tombol manual ON saat tanah masih banjir (>= 80%)
    pump_resp = client.post("/api/v1/pump", json={"device_id": "esp32-kopi-gh01", "pump_on": True})
    assert pump_resp.status_code == 200
    pump_body = pump_resp.json()
    assert pump_body["current_pump_on"] is False
    assert pump_body["ack"]["status"] == "BLOCKED_AUTO_FLOOD_GUARD"

    # Uji GET /api/v1/stats (C6)
    stats_resp = client.get("/api/v1/stats")
    assert stats_resp.status_code == 200
    stats = stats_resp.json()
    assert stats["total_telemetry_received"] == 3
    assert stats["soil_pct_stats"]["min"] == 30.0
    assert stats["soil_pct_stats"]["max"] == 85.0
    assert stats["soil_pct_stats"]["latest"] == 85.0
    assert stats["auto_flood_guard"]["is_locked"] is True
    assert stats["auto_flood_guard"]["trigger_count"] >= 1
    assert stats["auto_flood_guard"]["blocked_manual_on_count"] == 1

    # Pemulihan otomatis saat kelembapan turun di bawah 70%
    rec_resp = client.post("/api/v1/telemetry", json=valid_payload(seq=4, soil_pct=65.0, pump_on=False))
    assert rec_resp.status_code == 201
    stats_after = client.get("/api/v1/stats").json()
    assert stats_after["auto_flood_guard"]["is_locked"] is False
