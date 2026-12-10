#!/usr/bin/env bash
# ==============================================================================
# Skrip Eksperimen Lab-5: Emulasi Jaringan Linux tc netem (Skenario A, B, C)
# Mengukur CoAP_CON, CoAP_NON, dan HTTP_TCP (P50/P95 RTT & Delivery Ratio),
# menyimpan hasil ke CSV, menghasilkan grafik C3, dan mereset aturan tc.
# ==============================================================================
set -euo pipefail

IFACE="${IFACE:-eth0}"
CSV_OUT="${CSV_OUT:-lab5_tc_netem_results.csv}"
COAP_HOST="${COAP_SERVER_HOST:-lab5-coap-server}"
COAP_PORT="${COAP_SERVER_PORT:-5683}"
HTTP_URL="${HTTP_BRIDGE_URL:-http://lab5-coap-bridge:5050/api/state}"

cleanup_tc() {
  echo "[TC-RESET] Menghapus aturan tc netem pada interface ${IFACE}..."
  tc qdisc del dev "${IFACE}" root 2>/dev/null || true
  tc qdisc show dev "${IFACE}" || true
}

trap cleanup_tc EXIT

rm -f "${CSV_OUT}"

echo "=== SKENARIO A: Baseline / Jaringan Normal (0ms delay, 0% loss) ==="
cleanup_tc
python3 coap_qos_benchmark.py --host "${COAP_HOST}" --port "${COAP_PORT}" --http-url "${HTTP_URL}" --scenario "A_Normal" --count 25 --csv "${CSV_OUT}"

echo "=== SKENARIO B: Delay & Jitter Tinggi (150ms +- 30ms normal) ==="
tc qdisc replace dev "${IFACE}" root netem delay 150ms 30ms distribution normal
python3 coap_qos_benchmark.py --host "${COAP_HOST}" --port "${COAP_PORT}" --http-url "${HTTP_URL}" --scenario "B_Delay_150ms" --count 25 --csv "${CSV_OUT}"

echo "=== SKENARIO C: Packet Loss 20% + Delay 100ms ==="
tc qdisc replace dev "${IFACE}" root netem delay 100ms 20ms loss 20%
python3 coap_qos_benchmark.py --host "${COAP_HOST}" --port "${COAP_PORT}" --http-url "${HTTP_URL}" --scenario "C_Loss_20pct" --count 25 --csv "${CSV_OUT}"

cleanup_tc
python3 analyze_lab5_c3.py --csv "${CSV_OUT}" --out-png "lab5_c3_chart.png" --out-html "lab5_c3_charts.html"
echo "[SELESAI] Data tersimpan ke ${CSV_OUT}, grafik C3 ter-generate, dan aturan tc telah di-reset."
