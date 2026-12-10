"""
Container 1: lab5-coap-server
CoAP Server (UDP 5683) menyediakan resource:
- GET /.well-known/core (CoRE Link Format)
- GET /sensor/temp (mendukung Observe RFC 7641)
- GET /sensor/humidity (mendukung Observe RFC 7641)
- GET & PUT /actuator/siren (kendali sirine ON/OFF & mendukung Observe)
"""

import json
import math
import os
import socket
import threading
import time
import urllib.request

from coap_proto import (
    CF_JSON,
    CF_LINK_FORMAT,
    CODE_BAD_REQUEST,
    CODE_CHANGED,
    CODE_CONTENT,
    CODE_GET,
    CODE_METHOD_NOT_ALLOWED,
    CODE_NOT_FOUND,
    CODE_PUT,
    OPT_CONTENT_FORMAT,
    OPT_OBSERVE,
    TYPE_ACK,
    TYPE_CON,
    TYPE_NON,
    build_packet,
    encode_uint,
    parse_packet,
)

HOST = os.environ.get("COAP_HOST", "0.0.0.0")
PORT = int(os.environ.get("COAP_PORT", "5683"))
BRIDGE_URL = os.environ.get("BRIDGE_URL", "")
OBS_INTERVAL = float(os.environ.get("OBS_INTERVAL_SEC", "2.0"))

state_lock = threading.Lock()
sensor_state = {
    "temp_c": 26.8,
    "hum_pct": 57.5,
    "battery_pct": 98.5,
    "voltage_v": 4.18,
    "seq": 0,
    "siren": "OFF",
    "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
}

# observers[path][(addr, token)] = {"addr": addr, "token": token, "obs_seq": int}
observers: dict[str, dict[tuple[tuple[str, int], bytes], dict]] = {
    "/sensor/temp": {},
    "/sensor/humidity": {},
    "/sensor/battery": {},
    "/actuator/siren": {},
}

msg_id_counter = 1000


def next_msg_id() -> int:
    global msg_id_counter
    msg_id_counter = (msg_id_counter + 1) & 0xFFFF
    return msg_id_counter


def well_known_core_payload() -> bytes:
    links = (
        '</sensor/temp>;rt="temperature-c";if="sensor";obs,'
        '</sensor/humidity>;rt="humidity-pct";if="sensor";obs,'
        '</sensor/battery>;rt="battery-pct";if="sensor";obs,'
        '</actuator/siren>;rt="siren";if="actuator";obs'
    )
    return links.encode("utf-8")


def resource_payload(path: str) -> bytes | None:
    with state_lock:
        if path == "/sensor/temp":
            return json.dumps({
                "device_id": "thermosense-coap-01",
                "temp_c": sensor_state["temp_c"],
                "unit": "C",
                "seq": sensor_state["seq"],
                "ts": sensor_state["updated_at"],
            }).encode("utf-8")
        if path == "/sensor/humidity":
            return json.dumps({
                "device_id": "thermosense-coap-01",
                "hum_pct": sensor_state["hum_pct"],
                "unit": "%",
                "seq": sensor_state["seq"],
                "ts": sensor_state["updated_at"],
            }).encode("utf-8")
        if path == "/sensor/battery":
            return json.dumps({
                "device_id": "thermosense-coap-01",
                "battery_pct": sensor_state["battery_pct"],
                "voltage_v": sensor_state["voltage_v"],
                "low_battery": sensor_state["battery_pct"] < 20.0,
                "unit": "%",
                "seq": sensor_state["seq"],
                "ts": sensor_state["updated_at"],
            }).encode("utf-8")
        if path == "/actuator/siren":
            return json.dumps({
                "device_id": "thermosense-coap-01",
                "siren": sensor_state["siren"],
                "ts": sensor_state["updated_at"],
            }).encode("utf-8")
    return None


def notify_observers(sock: socket.socket, path: str) -> None:
    payload = resource_payload(path)
    if payload is None:
        return
    with state_lock:
        subs = list(observers.get(path, {}).values())
    for sub in subs:
        sub["obs_seq"] = (sub["obs_seq"] + 1) & 0xFFFFFF
        if sub["obs_seq"] < 2:
            sub["obs_seq"] = 2
        opts = [
            (OPT_OBSERVE, encode_uint(sub["obs_seq"])),
            (OPT_CONTENT_FORMAT, encode_uint(CF_JSON)),
        ]
        pkt = build_packet(
            msg_type=TYPE_NON,
            code=CODE_CONTENT,
            msg_id=next_msg_id(),
            token=sub["token"],
            options=opts,
            payload=payload,
        )
        try:
            sock.sendto(pkt, sub["addr"])
        except OSError:
            pass


def parse_siren_state(raw_payload: bytes) -> str | None:
    text = raw_payload.decode("utf-8", errors="ignore").strip()
    if not text:
        return None
    if text.upper() in ("ON", "1", "TRUE"):
        return "ON"
    if text.upper() in ("OFF", "0", "FALSE"):
        return "OFF"
    try:
        obj = json.loads(text)
        val = str(obj.get("siren", obj.get("state", ""))).strip().upper()
        if val in ("ON", "OFF"):
            return val
    except json.JSONDecodeError:
        pass
    return None


def handle_request(sock: socket.socket, data: bytes, addr: tuple[str, int]) -> None:
    try:
        req = parse_packet(data)
    except Exception as exc:
        print(f"[COAP-SERVER] Packet error from {addr}: {exc}", flush=True)
        return

    resp_type = TYPE_ACK if req["type"] == TYPE_CON else TYPE_NON
    path = req["path"]
    code = req["code"]
    token = req["token"]
    msg_id = req["msg_id"]
    obs = req["observe"]

    if path == "/.well-known/core":
        if code != CODE_GET:
            pkt = build_packet(resp_type, CODE_METHOD_NOT_ALLOWED, msg_id, token)
            sock.sendto(pkt, addr)
            return
        pkt = build_packet(
            resp_type,
            CODE_CONTENT,
            msg_id,
            token,
            options=[(OPT_CONTENT_FORMAT, encode_uint(CF_LINK_FORMAT))],
            payload=well_known_core_payload(),
        )
        sock.sendto(pkt, addr)
        print(f"[COAP-SERVER] GET /.well-known/core from {addr} -> 2.05 Content", flush=True)
        return

    if path in ("/sensor/temp", "/sensor/humidity", "/sensor/battery"):
        if code != CODE_GET:
            pkt = build_packet(resp_type, CODE_METHOD_NOT_ALLOWED, msg_id, token)
            sock.sendto(pkt, addr)
            return

        opts = [(OPT_CONTENT_FORMAT, encode_uint(CF_JSON))]
        if obs == 0:
            with state_lock:
                observers[path][(addr, token)] = {"addr": addr, "token": token, "obs_seq": 2}
            opts.append((OPT_OBSERVE, encode_uint(2)))
            print(f"[COAP-SERVER] Observe REGISTERED on {path} for {addr}", flush=True)
        elif obs == 1:
            with state_lock:
                observers[path].pop((addr, token), None)
            print(f"[COAP-SERVER] Observe CANCELLED on {path} for {addr}", flush=True)

        pkt = build_packet(resp_type, CODE_CONTENT, msg_id, token, options=opts, payload=resource_payload(path))
        sock.sendto(pkt, addr)
        return

    if path == "/actuator/siren":
        if code == CODE_GET:
            opts = [(OPT_CONTENT_FORMAT, encode_uint(CF_JSON))]
            if obs == 0:
                with state_lock:
                    observers[path][(addr, token)] = {"addr": addr, "token": token, "obs_seq": 2}
                opts.append((OPT_OBSERVE, encode_uint(2)))
            elif obs == 1:
                with state_lock:
                    observers[path].pop((addr, token), None)
            pkt = build_packet(resp_type, CODE_CONTENT, msg_id, token, options=opts, payload=resource_payload(path))
            sock.sendto(pkt, addr)
            return

        if code == CODE_PUT:
            new_state = parse_siren_state(req["payload"])
            if new_state is None:
                pkt = build_packet(resp_type, CODE_BAD_REQUEST, msg_id, token, payload=b'{"error":"Use ON/OFF or {state:ON}"}')
                sock.sendto(pkt, addr)
                return
            with state_lock:
                sensor_state["siren"] = new_state
                sensor_state["updated_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            pkt = build_packet(
                resp_type,
                CODE_CHANGED,
                msg_id,
                token,
                options=[(OPT_CONTENT_FORMAT, encode_uint(CF_JSON))],
                payload=resource_payload(path),
            )
            sock.sendto(pkt, addr)
            print(f"[COAP-SERVER] PUT /actuator/siren -> {new_state} (2.04 Changed) from {addr}", flush=True)
            notify_observers(sock, "/actuator/siren")
            return

        pkt = build_packet(resp_type, CODE_METHOD_NOT_ALLOWED, msg_id, token)
        sock.sendto(pkt, addr)
        return

    pkt = build_packet(resp_type, CODE_NOT_FOUND, msg_id, token, payload=b'{"error":"Not Found"}')
    sock.sendto(pkt, addr)


def sensor_simulator_loop(sock: socket.socket) -> None:
    phase = 0.0
    while True:
        time.sleep(OBS_INTERVAL)
        phase += 0.45
        with state_lock:
            sensor_state["seq"] += 1
            sensor_state["temp_c"] = round(28.5 + math.sin(phase) * 4.8, 1)
            sensor_state["hum_pct"] = round(58.0 + math.cos(phase * 0.7) * 14.0, 1)
            new_bat = sensor_state["battery_pct"] - 0.1
            if new_bat < 15.0:
                new_bat = 99.0
            sensor_state["battery_pct"] = round(new_bat, 1)
            sensor_state["voltage_v"] = round(3.3 + (sensor_state["battery_pct"] / 100.0) * 0.9, 2)
            sensor_state["updated_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        notify_observers(sock, "/sensor/temp")
        notify_observers(sock, "/sensor/humidity")
        notify_observers(sock, "/sensor/battery")


def heartbeat_loop() -> None:
    if not BRIDGE_URL:
        return
    while True:
        try:
            body = json.dumps({"container": "lab5-coap-server", "status": "UP", "port": f"{PORT}/udp"}).encode("utf-8")
            req = urllib.request.Request(
                f"{BRIDGE_URL.rstrip('/')}/api/heartbeat",
                data=body,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            urllib.request.urlopen(req, timeout=2).close()
        except Exception:
            pass
        time.sleep(5)


def main() -> None:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind((HOST, PORT))
    print(f"[COAP-SERVER] Listening on UDP {HOST}:{PORT}", flush=True)

    threading.Thread(target=sensor_simulator_loop, args=(sock,), daemon=True).start()
    threading.Thread(target=heartbeat_loop, daemon=True).start()

    while True:
        data, addr = sock.recvfrom(2048)
        handle_request(sock, data, addr)


if __name__ == "__main__":
    main()
