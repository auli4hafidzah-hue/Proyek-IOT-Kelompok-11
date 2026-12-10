#!/usr/bin/env python3
"""
MQTT Monitor Subscriber — Lab-4 (Minggu Ke-6)
Kelompok 11 — THERMOSENSE (Prodi S1 Informatika FT UNIB)

Mendukung pengujian:
- Wildcard topik (+ dan #)
- Observasi flag [RETAINED] pada pesan LWT / status
- Persistent Session (--persistent --client-id <id> --qos 1) & SessionPresent
"""

import argparse
from datetime import datetime
import signal
import sys
import paho.mqtt.client as mqtt


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Monitor subscriber MQTT untuk Lab-4 (Wildcard, Retained, Persistent Session)"
    )
    parser.add_argument("--host", default="127.0.0.1", help="Alamat host broker MQTT (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=1883, help="Port broker MQTT (default: 1883)")
    parser.add_argument(
        "--topic",
        default="unib/kelompok11/#",
        help="Filter topik MQTT dengan wildcard + atau # (default: unib/kelompok11/#)",
    )
    parser.add_argument("--qos", type=int, choices=[0, 1, 2], default=2, help="QoS langganan (0, 1, atau 2)")
    parser.add_argument(
        "--persistent",
        action="store_true",
        help="Aktifkan Persistent Session (clean_session=False) untuk uji antrean offline",
    )
    parser.add_argument(
        "--client-id",
        default="",
        help="Client ID tetap (wajib unik saat menggunakan --persistent, contoh: tim11-sub)",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    clean_session = not args.persistent
    client_id = args.client_id.strip() or ("kelompok11-sub-persistent" if args.persistent else "")

    stats = {"total": 0, "retained": 0}

    client = mqtt.Client(
        callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
        client_id=client_id,
        clean_session=clean_session,
        protocol=mqtt.MQTTv311,
    )

    def on_connect(client_obj, userdata, flags, reason_code, properties):
        ts = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        if reason_code == 0:
            print(
                f"[{ts}] [CONNECTED] host={args.host}:{args.port} client_id={client_id or '<auto>'} "
                f"clean_session={clean_session} SessionPresent={flags.session_present}"
            )
            client_obj.subscribe(args.topic, qos=args.qos)
            print(f"[{ts}] [SUBSCRIBED] topic='{args.topic}' requested_qos={args.qos}")
        else:
            print(f"[{ts}] [CONNECT ERROR] reason_code={reason_code}")

    def on_message(client_obj, userdata, msg):
        ts = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        stats["total"] += 1
        retained_tag = " [RETAINED]" if msg.retain else ""
        if msg.retain:
            stats["retained"] += 1
        payload_text = msg.payload.decode("utf-8", errors="replace")
        print(f"[{ts}] [MSG #{stats['total']}]{retained_tag} qos={msg.qos} topic={msg.topic} -> {payload_text}")

    def on_disconnect(client_obj, userdata, disconnect_flags, reason_code, properties):
        ts = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        print(f"[{ts}] [DISCONNECTED] reason_code={reason_code}")

    client.on_connect = on_connect
    client.on_message = on_message
    client.on_disconnect = on_disconnect

    def handle_sigint(signum, frame):
        ts = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        print(
            f"\n[{ts}] [STOP] Menutup koneksi secara sopan (DISCONNECT)... "
            f"Total diterima={stats['total']} (Retained={stats['retained']})"
        )
        client.disconnect()
        client.loop_stop()
        sys.exit(0)

    signal.signal(signal.SIGINT, handle_sigint)

    client.connect(args.host, args.port, keepalive=60)
    client.loop_forever()


if __name__ == "__main__":
    main()
