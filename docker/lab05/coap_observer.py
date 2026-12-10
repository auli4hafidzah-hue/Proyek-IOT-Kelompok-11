"""
Container 2: lab5-coap-observer
CoAP Client yang melakukan:
1. Resource Discovery via GET /.well-known/core
2. Observe subscription (RFC 7641) ke /sensor/temp dan /actuator/siren
3. Otomasi: mengirim PUT /actuator/siren (ON jika temp >= 32C, OFF jika < 30C)
4. Mengirim data Observe ke lab5-coap-bridge HTTP API
"""

import json
import os
import random
import socket
import threading
import time
import urllib.request

from coap_proto import (
    CF_JSON,
    CODE_GET,
    CODE_PUT,
    OPT_CONTENT_FORMAT,
    OPT_OBSERVE,
    TYPE_CON,
    build_packet,
    encode_uint,
    make_uri_options,
    parse_packet,
    random_token,
)

COAP_SERVER_HOST = os.environ.get("COAP_SERVER_HOST", "127.0.0.1")
COAP_SERVER_PORT = int(os.environ.get("COAP_SERVER_PORT", "5683"))
BRIDGE_URL = os.environ.get("BRIDGE_URL", "http://127.0.0.1:5050")
SIREN_THRESHOLD_C = float(os.environ.get("SIREN_THRESHOLD_C", "32.0"))


def post_bridge(endpoint: str, payload: dict) -> None:
    try:
        req = urllib.request.Request(
            f"{BRIDGE_URL.rstrip('/')}{endpoint}",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        urllib.request.urlopen(req, timeout=2).close()
    except Exception:
        pass


def send_coap_request(
    sock: socket.socket,
    code: int,
    path: str,
    options: list[tuple[int, bytes]] | None = None,
    payload: bytes = b"",
    token: bytes | None = None,
) -> dict:
    tok = token or random_token(4)
    msg_id = random.randint(1, 65000)
    all_opts = make_uri_options(path) + (options or [])
    pkt = build_packet(TYPE_CON, code, msg_id, tok, all_opts, payload)
    sock.sendto(pkt, (COAP_SERVER_HOST, COAP_SERVER_PORT))
    data, _ = sock.recvfrom(2048)
    return parse_packet(data)


def heartbeat_loop() -> None:
    while True:
        post_bridge("/api/heartbeat", {"container": "lab5-coap-observer", "status": "UP", "role": "Observe + Siren Rule"})
        time.sleep(5)


def main() -> None:
    threading.Thread(target=heartbeat_loop, daemon=True).start()
    time.sleep(1.5)

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(5.0)

    # 1. Discovery /.well-known/core
    while True:
        try:
            disc = send_coap_request(sock, CODE_GET, "/.well-known/core")
            links = disc["payload"].decode("utf-8", errors="replace")
            print(f"[COAP-OBSERVER] /.well-known/core -> {disc['code_str']} | {links}", flush=True)
            post_bridge("/api/discovery", {"code": disc["code_str"], "links": links})
            break
        except Exception as exc:
            print(f"[COAP-OBSERVER] Waiting for coap-server ({exc})...", flush=True)
            time.sleep(2)

    # 2. Register Observe on /sensor/temp and /actuator/siren
    temp_token = random_token(4)
    siren_token = random_token(4)

    reg_temp = send_coap_request(sock, CODE_GET, "/sensor/temp", options=[(OPT_OBSERVE, encode_uint(0))], token=temp_token)
    print(f"[COAP-OBSERVER] Subscribed /sensor/temp (obs={reg_temp['observe']}): {reg_temp['payload'].decode()}", flush=True)

    reg_siren = send_coap_request(sock, CODE_GET, "/actuator/siren", options=[(OPT_OBSERVE, encode_uint(0))], token=siren_token)
    print(f"[COAP-OBSERVER] Subscribed /actuator/siren (obs={reg_siren['observe']}): {reg_siren['payload'].decode()}", flush=True)

    # 3. Listen for Observe notifications
    sock.settimeout(10.0)
    ctrl_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    ctrl_sock.settimeout(3.0)
    last_siren_cmd = "OFF"

    while True:
        try:
            data, _ = sock.recvfrom(2048)
            pkt = parse_packet(data)
            body = json.loads(pkt["payload"].decode("utf-8"))
            if pkt["token"] == temp_token:
                print(f"[OBSERVE /sensor/temp] obs_seq={pkt['observe']} data={body}", flush=True)
                post_bridge("/api/observe", {"path": "/sensor/temp", "obs_seq": pkt["observe"], "data": body})

                temp_c = float(body.get("temp_c", 0))
                desired = "ON" if temp_c >= SIREN_THRESHOLD_C else ("OFF" if temp_c < SIREN_THRESHOLD_C - 2.0 else last_siren_cmd)
                if desired != last_siren_cmd:
                    last_siren_cmd = desired
                    put_resp = send_coap_request(
                        ctrl_sock,
                        CODE_PUT,
                        "/actuator/siren",
                        options=[(OPT_CONTENT_FORMAT, encode_uint(CF_JSON))],
                        payload=json.dumps({"state": desired}).encode("utf-8"),
                    )
                    print(f"[AUTO-SIREN] PUT /actuator/siren={desired} -> {put_resp['code_str']}", flush=True)
            elif pkt["token"] == siren_token:
                print(f"[OBSERVE /actuator/siren] obs_seq={pkt['observe']} data={body}", flush=True)
                post_bridge("/api/observe", {"path": "/actuator/siren", "obs_seq": pkt["observe"], "data": body})
        except socket.timeout:
            continue
        except Exception as exc:
            print(f"[COAP-OBSERVER] Error: {exc}", flush=True)
            time.sleep(1)


if __name__ == "__main__":
    main()
