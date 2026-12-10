"""
Benchmark CoAP & HTTP QoS untuk Eksperimen tc netem (Skenario A, B, C) Lab-5.
Menghitung Delivery Ratio (%), P50 RTT (Median), P95 RTT (Tail Latency),
Mean RTT, Std Dev, dan Retransmisi, lalu menyimpannya ke file CSV.
"""

import argparse
import csv
import math
import os
import random
import socket
import time
import urllib.request

from coap_proto import (
    CODE_GET,
    TYPE_CON,
    TYPE_NON,
    build_packet,
    make_uri_options,
    parse_packet,
    random_token,
)


def percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return round(sorted_vals[0], 2)
    k = (len(sorted_vals) - 1) * (pct / 100.0)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return round(sorted_vals[int(k)], 2)
    val = sorted_vals[f] + (k - f) * (sorted_vals[c] - sorted_vals[f])
    return round(val, 2)


def summarize_samples(sent: int, rtts_ms: list[float], retransmissions: int) -> dict:
    received = len(rtts_ms)
    delivery_pct = round((received / sent) * 100.0, 1) if sent else 0.0
    ordered = sorted(rtts_ms)
    mean_rtt = round(sum(ordered) / received, 2) if received else 0.0
    var = sum((x - mean_rtt) ** 2 for x in ordered) / (received - 1) if received > 1 else 0.0
    std_rtt = round(math.sqrt(var), 2)
    return {
        "sent": sent,
        "received": received,
        "delivery_pct": delivery_pct,
        "p50_rtt_ms": percentile(ordered, 50.0),
        "p95_rtt_ms": percentile(ordered, 95.0),
        "mean_rtt_ms": mean_rtt,
        "std_rtt_ms": std_rtt,
        "retransmissions": retransmissions,
    }


def measure_coap(host: str, port: int, msg_type: int, count: int, timeout_s: float = 0.8, max_retransmit: int = 3) -> dict:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(timeout_s)
    rtts_ms = []
    retransmissions = 0

    try:
        for _ in range(count):
            tok = random_token(4)
            msg_id = random.randint(1, 65000)
            pkt = build_packet(msg_type, CODE_GET, msg_id, tok, make_uri_options("/sensor/temp"))

            t0 = time.perf_counter()
            attempts = 0
            limit = max_retransmit if msg_type == TYPE_CON else 0

            while attempts <= limit:
                sock.sendto(pkt, (host, port))
                try:
                    raw, _ = sock.recvfrom(2048)
                    resp = parse_packet(raw)
                    if resp["token"] == tok:
                        rtts_ms.append((time.perf_counter() - t0) * 1000.0)
                        break
                except socket.timeout:
                    attempts += 1
                    if attempts <= limit:
                        retransmissions += 1
    finally:
        sock.close()

    return summarize_samples(count, rtts_ms, retransmissions)


def measure_http(http_url: str, count: int, timeout_s: float = 2.0) -> dict:
    rtts_ms = []
    for _ in range(count):
        t0 = time.perf_counter()
        try:
            with urllib.request.urlopen(http_url, timeout=timeout_s) as resp:
                resp.read()
                if 200 <= resp.status < 300:
                    rtts_ms.append((time.perf_counter() - t0) * 1000.0)
        except Exception:
            pass
    return summarize_samples(count, rtts_ms, 0)


def main() -> None:
    parser = argparse.ArgumentParser(description="CoAP & HTTP QoS Benchmark (P50/P95 RTT & Delivery Ratio)")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=5683)
    parser.add_argument("--http-url", default="", help="Opsional: URL HTTP Bridge untuk pembanding (mis. http://127.0.0.1:5050/api/state)")
    parser.add_argument("--scenario", required=True)
    parser.add_argument("--count", type=int, default=20)
    parser.add_argument("--csv", default="lab5_tc_netem_results.csv")
    args = parser.parse_args()

    file_exists = os.path.exists(args.csv) and os.path.getsize(args.csv) > 0
    rows = []

    for label, mtype, note in [
        ("CoAP_CON", TYPE_CON, "Confirmable (ACK + Retransmisi)"),
        ("CoAP_NON", TYPE_NON, "Non-Confirmable (Tanpa Retransmisi)"),
    ]:
        res = measure_coap(args.host, args.port, mtype, args.count)
        rows.append([
            args.scenario,
            label,
            res["sent"],
            res["received"],
            res["delivery_pct"],
            res["p50_rtt_ms"],
            res["p95_rtt_ms"],
            res["mean_rtt_ms"],
            res["std_rtt_ms"],
            res["retransmissions"],
            note,
        ])
        print(
            f"[{args.scenario} | {label}] delivery={res['delivery_pct']}% "
            f"| P50={res['p50_rtt_ms']}ms | P95={res['p95_rtt_ms']}ms "
            f"| mean={res['mean_rtt_ms']}±{res['std_rtt_ms']}ms | retx={res['retransmissions']}"
        )

    if args.http_url:
        hres = measure_http(args.http_url, args.count)
        rows.append([
            args.scenario,
            "HTTP_TCP",
            hres["sent"],
            hres["received"],
            hres["delivery_pct"],
            hres["p50_rtt_ms"],
            hres["p95_rtt_ms"],
            hres["mean_rtt_ms"],
            hres["std_rtt_ms"],
            0,
            "HTTP/1.1 over TCP (3-way handshake + TCP retx)",
        ])
        print(
            f"[{args.scenario} | HTTP_TCP] delivery={hres['delivery_pct']}% "
            f"| P50={hres['p50_rtt_ms']}ms | P95={hres['p95_rtt_ms']}ms "
            f"| mean={hres['mean_rtt_ms']}±{hres['std_rtt_ms']}ms"
        )

    with open(args.csv, "a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        if not file_exists:
            writer.writerow([
                "scenario", "protocol", "sent", "received", "delivery_pct",
                "p50_rtt_ms", "p95_rtt_ms", "mean_rtt_ms", "std_rtt_ms",
                "retransmissions", "notes",
            ])
        writer.writerows(rows)


if __name__ == "__main__":
    main()
