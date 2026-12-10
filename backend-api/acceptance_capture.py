"""Generate the HTTP/WebSocket traffic used by the acceptance packet capture.

Start the API first, then start a capture filtered to its TCP port and run:
    python acceptance_capture.py --base-url http://127.0.0.1:8765
"""
from __future__ import annotations

import argparse
import json

import httpx
from websockets.sync.client import connect


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    args = parser.parse_args()
    base = args.base_url.rstrip("/")
    payload = {
        "device_id": "esp32-kopi-gh01",
        "seq": 1,
        "adc_raw": 2325,
        "soil_mv_avg": 1875,
        "soil_pct": 50.0,
        "temp_c": 31.5,
        "air_hum_pct": 68.0,
        "pump_on": True,
        "relay_switches": 1,
        "fan_pwm_pct": 34.9,
        "ctrl_mode": "HYSTERESIS",
        "fault": "NONE",
    }

    with httpx.Client(timeout=5) as client:
        valid = client.post(f"{base}/api/v1/telemetry", json=payload)
        invalid_payload = {**payload, "soil_pct": 150}
        invalid = client.post(f"{base}/api/v1/telemetry", json=invalid_payload)
        dashboard = client.get(f"{base}/")
        swagger = client.get(f"{base}/docs")
        assert valid.status_code == 201, valid.text
        assert invalid.status_code == 422, invalid.text
        assert dashboard.status_code == 200, dashboard.status_code
        assert swagger.status_code == 200, swagger.status_code

        flood_payload = {**payload, "device_id": "flood-test-device", "seq": 0}
        accepted = 0
        flood_response = None
        for seq in range(31):
            flood_payload["seq"] = seq
            response = client.post(f"{base}/api/v1/telemetry", json=flood_payload)
            if response.status_code == 201:
                accepted += 1
            else:
                flood_response = response.status_code
                break
        stats = client.get(f"{base}/api/v1/stats")
        assert stats.status_code == 200, stats.text
        assert flood_response == 429, f"Expected 429 after flood, got {flood_response}"

    ws_url = base.replace("https://", "wss://").replace("http://", "ws://") + "/ws"
    with connect(ws_url, open_timeout=5) as websocket:
        connected = json.loads(websocket.recv())
        websocket.send(json.dumps({"action": "set_pump", "on": True}))
        pushed = json.loads(websocket.recv())
        ack = json.loads(websocket.recv())
        assert connected["type"] == "connected", connected
        assert pushed.get("event") == "WS-PUSH", pushed
        assert ack.get("event") == "ACK" and ack.get("seq") == pushed.get("seq"), ack

    print(f"POST valid={valid.status_code}; invalid={invalid.status_code}; dashboard={dashboard.status_code}; Swagger={swagger.status_code}")
    print(f"Flood guard accepted={accepted}, then returned={flood_response}; stats={stats.status_code}")
    print(f"WebSocket connected={connected['type']}; push={pushed['event']}; ack={ack['event']} #{ack['seq']}")
    print("Keep capture running until the final line above appears, then stop it and open the resulting pcapng in Wireshark.")


if __name__ == "__main__":
    main()
