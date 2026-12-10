#!/usr/bin/env python3
"""
MQTT Device Simulator — Lab-4 (Minggu Ke-6)
Kelompok 11 — THERMOSENSE (Prodi S1 Informatika FT UNIB)

Mendukung pengujian:
- Publikasi telemetri pada QoS 0, 1, dan 2
- Registrasi Last Will and Testament (LWT) dengan will_set(..., qos=1, retain=True)
- Simulasi pemutusan mendadak (--crash-after N) menggunakan os._exit(1) tanpa paket DISCONNECT
- Pengiriman jumlah pesan terbatas (--count N) untuk uji Persistent Session
"""

import argparse
from datetime import datetime
import json
import os
import random
import signal
import sys
import time
import paho.mqtt.client as mqtt


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Simulator node sensor MQTT untuk uji QoS 0/1/2, Retained, dan LWT crash-test"
    )
    parser.add_argument("--host", default="127.0.0.1", help="Alamat host broker MQTT (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=1883, help="Port broker MQTT (default: 1883)")
    parser.add_argument("--group-id", default="kelompok11", help="ID kelompok / lokasi kebun (default: kelompok11)")
    parser.add_argument("--node-id", default="kebun-kopi-01", help="ID perangkat sensor (default: kebun-kopi-01)")
    parser.add_argument("--qos", type=int, choices=[0, 1, 2], default=1, help="QoS publikasi telemetri (0, 1, atau 2)")
    parser.add_argument("--keepalive", type=int, default=60, help="Interval Keep-Alive dalam detik (default: 60)")
    parser.add_argument("--interval", type=float, default=2.0, help="Interval publikasi dalam detik (default: 2.0)")
    parser.add_argument("--count", type=int, default=0, help="Jumlah pesan yang dikirim (0 = terus menerus)")
    parser.add_argument(
        "--crash-after",
        type=float,
        default=0.0,
        help="Simulasikan crash mendadak setelah N detik via os._exit(1) tanpa DISCONNECT",
    )
    parser.add_argument(
        "--clear-retained",
        action="store_true",
        help="Hapus pesan retained pada topik status dengan mengirim payload kosong (retain=True) lalu keluar",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    base_topic = f"unib/{args.group_id}/{args.node_id}"
    topic_status = f"{base_topic}/status"
    topic_telemetry = f"{base_topic}/telemetry"
    client_id = f"unib-{args.group_id}-{args.node_id}-sim"

    client = mqtt.Client(
        callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
        client_id=client_id,
        clean_session=True,
        protocol=mqtt.MQTTv311,
    )

    lwt_payload = json.dumps({
        "node_id": args.node_id,
        "status": "offline",
        "reason": "lwt_unexpected_disconnect",
    })
    client.will_set(topic_status, payload=lwt_payload, qos=1, retain=True)

    connected_flag = {"ready": False}

    def on_connect(client_obj, userdata, flags, reason_code, properties):
        ts = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        if reason_code == 0:
            connected_flag["ready"] = True
            print(
                f"[{ts}] [CONNECTED] client_id={client_id} broker={args.host}:{args.port} "
                f"keepalive={args.keepalive}s qos={args.qos}"
            )
            if not args.clear_retained:
                online_payload = json.dumps({
                    "node_id": args.node_id,
                    "status": "online",
                    "ts": datetime.now().isoformat(timespec="seconds"),
                })
                client_obj.publish(topic_status, payload=online_payload, qos=1, retain=True)
                print(f"[{ts}] [STATUS RETAINED] {topic_status} -> {online_payload}")
        else:
            print(f"[{ts}] [CONNECT ERROR] reason_code={reason_code}")

    client.on_connect = on_connect

    def handle_sigint(signum, frame):
        ts = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        print(f"\n[{ts}] [GRACEFUL SHUTDOWN] Mengirim status offline normal & paket DISCONNECT...")
        offline_payload = json.dumps({
            "node_id": args.node_id,
            "status": "offline",
            "reason": "graceful_disconnect",
        })
        info = client.publish(topic_status, payload=offline_payload, qos=1, retain=True)
        info.wait_for_publish(timeout=3.0)
        client.disconnect()
        client.loop_stop()
        sys.exit(0)

    signal.signal(signal.SIGINT, handle_sigint)

    t_start = time.time()
    client.connect(args.host, args.port, keepalive=args.keepalive)
    client.loop_start()

    while not connected_flag["ready"] and (time.time() - t_start) < 5.0:
        time.sleep(0.05)

    if args.clear_retained:
        ts = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        info = client.publish(topic_status, payload=b"", qos=1, retain=True)
        info.wait_for_publish(timeout=3.0)
        print(f"[{ts}] [CLEAR RETAINED] Payload kosong (retain=True) dikirim ke {topic_status}")
        client.disconnect()
        client.loop_stop()
        return

    seq = 0
    while True:
        # Jika --crash-after N aktif, keluar paksa via os._exit(1) TANPA paket DISCONNECT!
        if args.crash_after > 0 and (time.time() - t_start) >= args.crash_after:
            ts_crash = datetime.now().strftime("%H:%M:%S.%f")[:-3]
            print(
                f"[{ts_crash}] [SIMULATED CRASH] Keluar paksa via os._exit(1) TANPA DISCONNECT "
                f"(t_elapsed={time.time() - t_start:.2f}s). Broker akan memicu LWT setelah ~{1.5 * args.keepalive:.1f}s!"
            )
            sys.stdout.flush()
            os._exit(1)

        seq += 1
        soil_pct = round(random.uniform(32.0, 68.0), 1)
        temp_c = round(random.uniform(24.5, 31.5), 1)
        air_hum = round(random.uniform(62.0, 82.0), 1)
        payload = json.dumps({
            "node_id": args.node_id,
            "seq": seq,
            "temp_c": temp_c,
            "air_hum_pct": air_hum,
            "soil_moisture_pct": soil_pct,
            "pump_on": soil_pct < 35.0,
            "ts": datetime.now().isoformat(timespec="seconds"),
        })

        ts_pub = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        info = client.publish(topic_telemetry, payload=payload, qos=args.qos, retain=False)
        if args.qos > 0:
            info.wait_for_publish(timeout=5.0)
        print(f"[{ts_pub}] [PUB seq={seq} qos={args.qos}] {topic_telemetry} -> {payload}")

        if args.count > 0 and seq >= args.count:
            print(f"[{ts_pub}] [DONE] {seq} pesan terkirim. Menutup koneksi secara sopan.")
            client.disconnect()
            client.loop_stop()
            break

        time.sleep(args.interval)


if __name__ == "__main__":
    main()
