"""
Container 4: lab5-coap-tester
Menjalankan verifikasi otomatis Lab-5 terhadap coap-server:
1. GET /.well-known/core (Resource Discovery)
2. PUT /actuator/siren (ON -> 2.04 Changed, verifikasi GET, lalu OFF -> 2.04 Changed)
3. Observe (RFC 7641) pada /sensor/temp (menerima >= 2 notifikasi real-time tanpa galat, lalu cancel Observe=1)
"""

import json
import os
import random
import socket
import sys
import time
import urllib.request

from coap_proto import (
    CF_JSON,
    CODE_CHANGED,
    CODE_CONTENT,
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
STAY_ALIVE = os.environ.get("STAY_ALIVE", "1") == "1"


def send_req(sock: socket.socket, code: int, path: str, opts=None, payload: bytes = b"", token: bytes | None = None) -> dict:
    tok = token or random_token(4)
    all_opts = make_uri_options(path) + (opts or [])
    pkt = build_packet(TYPE_CON, code, random.randint(1, 65000), tok, all_opts, payload)
    sock.sendto(pkt, (COAP_SERVER_HOST, COAP_SERVER_PORT))
    data, _ = sock.recvfrom(2048)
    return parse_packet(data)


def post_bridge(endpoint: str, payload: dict) -> None:
    if not BRIDGE_URL:
        return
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


def run_suite() -> dict:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(5.0)
    results = {"discovery": False, "battery_c6": False, "put_siren": False, "observe": False, "details": {}}

    # Tunggu server siap
    for _ in range(10):
        try:
            disc = send_req(sock, CODE_GET, "/.well-known/core")
            links = disc["payload"].decode("utf-8", errors="replace")
            assert disc["code"] == CODE_CONTENT, f"Expected 2.05, got {disc['code_str']}"
            assert "</sensor/temp>" in links and "</sensor/battery>" in links and "</actuator/siren>" in links
            results["discovery"] = True
            results["details"]["well_known_core"] = {"code": disc["code_str"], "links": links}
            print(f"[PASS] 1. GET /.well-known/core -> {disc['code_str']} | {links}", flush=True)
            break
        except Exception as exc:
            time.sleep(1)

    if not results["discovery"]:
        raise RuntimeError("Discovery /.well-known/core gagal")

    # 1b. Uji Resource Baru C6: GET /sensor/battery
    bat_resp = send_req(sock, CODE_GET, "/sensor/battery")
    assert bat_resp["code"] == CODE_CONTENT, f"Expected 2.05 for /sensor/battery, got {bat_resp['code_str']}"
    bat_json = json.loads(bat_resp["payload"].decode("utf-8"))
    assert "battery_pct" in bat_json and "voltage_v" in bat_json
    results["battery_c6"] = True
    results["details"]["battery_c6"] = bat_json
    print(f"[PASS] 1b. GET /sensor/battery (C6) -> {bat_resp['code_str']} | {bat_json}", flush=True)

    # 2. Uji PUT /actuator/siren ON & OFF
    put_on = send_req(
        sock,
        CODE_PUT,
        "/actuator/siren",
        opts=[(OPT_CONTENT_FORMAT, encode_uint(CF_JSON))],
        payload=b'{"state":"ON"}',
    )
    assert put_on["code"] == CODE_CHANGED, f"Expected 2.04, got {put_on['code_str']}"
    body_on = json.loads(put_on["payload"].decode("utf-8"))
    assert body_on["siren"] == "ON"

    get_siren = send_req(sock, CODE_GET, "/actuator/siren")
    assert json.loads(get_siren["payload"].decode("utf-8"))["siren"] == "ON"

    put_off = send_req(
        sock,
        CODE_PUT,
        "/actuator/siren",
        opts=[(OPT_CONTENT_FORMAT, encode_uint(CF_JSON))],
        payload=b'{"state":"OFF"}',
    )
    assert put_off["code"] == CODE_CHANGED
    body_off = json.loads(put_off["payload"].decode("utf-8"))
    assert body_off["siren"] == "OFF"

    results["put_siren"] = True
    results["details"]["put_siren"] = {"on_code": put_on["code_str"], "off_code": put_off["code_str"]}
    print(f"[PASS] 2. PUT /actuator/siren (ON={put_on['code_str']}, OFF={put_off['code_str']})", flush=True)

    # 3. Uji Observe /sensor/temp
    obs_tok = random_token(4)
    reg = send_req(sock, CODE_GET, "/sensor/temp", opts=[(OPT_OBSERVE, encode_uint(0))], token=obs_tok)
    assert reg["code"] == CODE_CONTENT and reg["observe"] is not None
    notifications = []
    sock.settimeout(6.0)
    for _ in range(2):
        raw, _ = sock.recvfrom(2048)
        notif = parse_packet(raw)
        if notif["token"] == obs_tok and notif["observe"] is not None:
            notifications.append({"obs_seq": notif["observe"], "data": json.loads(notif["payload"].decode("utf-8"))})

    assert len(notifications) >= 2
    # Cancel Observe (Observe = 1)
    cancel = send_req(sock, CODE_GET, "/sensor/temp", opts=[(OPT_OBSERVE, encode_uint(1))], token=obs_tok)
    assert cancel["code"] == CODE_CONTENT

    results["observe"] = True
    results["details"]["observe"] = {"initial_obs": reg["observe"], "notifications": notifications}
    print(f"[PASS] 3. Observe /sensor/temp -> diterima {len(notifications)} notifikasi: {notifications}", flush=True)

    sock.close()
    return results


def main() -> None:
    res = run_suite()
    post_bridge("/api/test-results", res)
    post_bridge("/api/heartbeat", {"container": "lab5-coap-tester", "status": "UP", "tests_passed": True})

    if STAY_ALIVE:
        while True:
            post_bridge("/api/heartbeat", {"container": "lab5-coap-tester", "status": "UP", "tests_passed": True})
            time.sleep(5)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"[FAIL] {exc}", file=sys.stderr, flush=True)
        sys.exit(1)
