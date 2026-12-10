"""
Container 3: lab5-coap-bridge
HTTP Bridge & Web Monitor untuk Lab-5 CoAP Stack (Port 5050).
Menyediakan REST API untuk memicu uji /.well-known/core, PUT /actuator/siren,
dan memantau status 4 kontainer Lab-5 + stream Observe.
"""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import random
import socket
import threading
import time

from coap_proto import (
    CF_JSON,
    CODE_GET,
    CODE_PUT,
    OPT_CONTENT_FORMAT,
    TYPE_CON,
    build_packet,
    encode_uint,
    make_uri_options,
    parse_packet,
    random_token,
)

HTTP_PORT = int(os.environ.get("BRIDGE_PORT", "5050"))
COAP_SERVER_HOST = os.environ.get("COAP_SERVER_HOST", "127.0.0.1")
COAP_SERVER_PORT = int(os.environ.get("COAP_SERVER_PORT", "5683"))

lock = threading.Lock()
bridge_state = {
    "containers": {
        "lab5-coap-bridge": {"container": "lab5-coap-bridge", "status": "UP", "port": f"{HTTP_PORT}/tcp", "last_seen": time.time()}
    },
    "discovery": None,
    "siren": "OFF",
    "latest_temp": None,
    "observe_log": [],
    "test_results": None,
}


def coap_call(code: int, path: str, payload: bytes = b"", extra_opts=None) -> dict:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(3.0)
    try:
        opts = make_uri_options(path) + (extra_opts or [])
        pkt = build_packet(TYPE_CON, code, random.randint(1, 65000), random_token(4), opts, payload)
        sock.sendto(pkt, (COAP_SERVER_HOST, COAP_SERVER_PORT))
        data, _ = sock.recvfrom(2048)
        return parse_packet(data)
    finally:
        sock.close()


DASHBOARD_HTML = """<!DOCTYPE html>
<html lang="id">
<head>
  <meta charset="UTF-8" />
  <title>Lab-5 CoAP Monitor — THERMOSENSE Kelompok 11</title>
  <style>
    body { font-family: 'Segoe UI', sans-serif; background: #0b1120; color: #f8fafc; margin: 0; padding: 24px; }
    .wrap { max-width: 1100px; margin: 0 auto; display: flex; flex-direction: column; gap: 16px; }
    .card { background: #111827; border: 1px solid #263449; border-radius: 12px; padding: 16px 20px; }
    h1 { margin: 0 0 4px; font-size: 1.3rem; }
    .sub { color: #94a3b8; font-size: 0.85rem; margin: 0; }
    .grid { display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; }
    .c-box { background: #1e293b; border-radius: 10px; padding: 12px; border: 1px solid #334155; }
    .up { color: #22c55e; font-weight: 700; }
    .btn { background: #2563eb; color: #fff; border: none; border-radius: 8px; padding: 8px 14px; cursor: pointer; font-weight: 600; margin-right: 8px; }
    .btn-red { background: #dc2626; }
    .btn-green { background: #16a34a; }
    pre { background: #090e1a; padding: 12px; border-radius: 8px; overflow-x: auto; font-size: 0.82rem; border: 1px solid #1e293b; }
  </style>
</head>
<body>
  <div class="wrap">
    <div class="card">
      <h1>📡 Lab-5 CoAP Multi-Container Monitor</h1>
      <p class="sub">Uji /.well-known/core, PUT /actuator/siren, &amp; Observe (RFC 7252 / RFC 7641)</p>
    </div>
    <div class="card">
      <h3>Status 4 Kontainer Lab-5</h3>
      <div id="containers" class="grid"></div>
    </div>
    <div class="card">
      <h3>Kontrol &amp; Uji CoAP Langsung</h3>
      <button class="btn" onclick="runDiscover()">🔍 Uji GET /.well-known/core</button>
      <button class="btn btn-red" onclick="setSiren('ON')">🚨 PUT /actuator/siren = ON</button>
      <button class="btn btn-green" onclick="setSiren('OFF')">🔕 PUT /actuator/siren = OFF</button>
      <pre id="actionOut">Klik tombol di atas untuk menguji endpoint CoAP...</pre>
    </div>
    <div class="card">
      <h3>Stream Notifikasi CoAP Observe</h3>
      <pre id="obsOut">Menunggu notifikasi Observe...</pre>
    </div>
  </div>
  <script>
    async function refresh() {
      const r = await fetch('/api/state');
      const d = await r.json();
      const box = document.getElementById('containers');
      box.innerHTML = Object.values(d.containers).map(c =>
        `<div class="c-box"><div><strong>${c.container}</strong></div><div class="up">${c.status}</div></div>`
      ).join('');
      document.getElementById('obsOut').textContent = JSON.stringify(d.observe_log.slice(0, 8), null, 2);
    }
    async function runDiscover() {
      const r = await fetch('/api/discover');
      document.getElementById('actionOut').textContent = JSON.stringify(await r.json(), null, 2);
    }
    async function setSiren(state) {
      const r = await fetch('/api/siren', { method: 'POST', headers: {'Content-Type':'application/json'}, body: JSON.stringify({state}) });
      document.getElementById('actionOut').textContent = JSON.stringify(await r.json(), null, 2);
      refresh();
    }
    setInterval(refresh, 1500);
    refresh();
  </script>
</body>
</html>
"""


class BridgeHandler(BaseHTTPRequestHandler):
    def _send_json(self, code: int, data: dict) -> None:
        raw = json.dumps(data).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, format: str, *args) -> None:
        return

    def do_GET(self) -> None:
        if self.path == "/":
            raw = DASHBOARD_HTML.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            return

        if self.path == "/api/state":
            with lock:
                bridge_state["containers"]["lab5-coap-bridge"]["last_seen"] = time.time()
                return self._send_json(200, bridge_state)

        if self.path == "/api/discover":
            try:
                resp = coap_call(CODE_GET, "/.well-known/core")
                links = resp["payload"].decode("utf-8", errors="replace")
                res = {"code": resp["code_str"], "links": links}
                with lock:
                    bridge_state["discovery"] = res
                return self._send_json(200, res)
            except Exception as exc:
                return self._send_json(502, {"error": str(exc)})

        self._send_json(404, {"error": "Not Found"})

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length) if length > 0 else b"{}"
        try:
            data = json.loads(body.decode("utf-8"))
        except Exception:
            return self._send_json(400, {"error": "Invalid JSON"})

        if self.path == "/api/heartbeat":
            name = data.get("container", "unknown")
            with lock:
                bridge_state["containers"][name] = {**data, "last_seen": time.time()}
            return self._send_json(200, {"ok": True})

        if self.path == "/api/discovery":
            with lock:
                bridge_state["discovery"] = data
            return self._send_json(200, {"ok": True})

        if self.path == "/api/observe":
            with lock:
                bridge_state["observe_log"].insert(0, data)
                bridge_state["observe_log"] = bridge_state["observe_log"][:30]
                if data.get("path") == "/sensor/temp":
                    bridge_state["latest_temp"] = data.get("data")
                if data.get("path") == "/actuator/siren":
                    bridge_state["siren"] = data.get("data", {}).get("siren", bridge_state["siren"])
            return self._send_json(200, {"ok": True})

        if self.path == "/api/test-results":
            with lock:
                bridge_state["test_results"] = data
            return self._send_json(200, {"ok": True})

        if self.path == "/api/siren":
            desired = str(data.get("state", "ON")).upper()
            try:
                resp = coap_call(
                    CODE_PUT,
                    "/actuator/siren",
                    payload=json.dumps({"state": desired}).encode("utf-8"),
                    extra_opts=[(OPT_CONTENT_FORMAT, encode_uint(CF_JSON))],
                )
                body_json = json.loads(resp["payload"].decode("utf-8"))
                with lock:
                    bridge_state["siren"] = body_json.get("siren", desired)
                return self._send_json(200, {"code": resp["code_str"], "response": body_json})
            except Exception as exc:
                return self._send_json(502, {"error": str(exc)})

        self._send_json(404, {"error": "Not Found"})


def main() -> None:
    server = ThreadingHTTPServer(("0.0.0.0", HTTP_PORT), BridgeHandler)
    print(f"[COAP-BRIDGE] HTTP API & Monitor listening on port {HTTP_PORT}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
