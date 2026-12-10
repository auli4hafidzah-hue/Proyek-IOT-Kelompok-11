"""
Generator Grafik & Interpretasi Statistik C3 untuk Lab-5:
- Grafik P50 RTT (Median) & P95 RTT (Tail Latency) per Skenario (A, B, C)
- Grafik Delivery Ratio (%) per Protokol (CoAP CON vs CoAP NON vs HTTP/TCP)
- Menghasilkan laporan visual HTML interaktif (lab5_c3_charts.html) dan gambar PNG (lab5_c3_chart.png)
"""

import argparse
import csv
import json
import os
from PIL import Image, ImageDraw, ImageFont


def load_csv(csv_path: str) -> list[dict]:
    rows = []
    with open(csv_path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for r in reader:
            rows.append({
                "scenario": r["scenario"],
                "protocol": r["protocol"],
                "sent": int(r["sent"]),
                "received": int(r["received"]),
                "delivery_pct": float(r["delivery_pct"]),
                "p50_rtt_ms": float(r["p50_rtt_ms"]),
                "p95_rtt_ms": float(r["p95_rtt_ms"]),
                "mean_rtt_ms": float(r["mean_rtt_ms"]),
                "std_rtt_ms": float(r["std_rtt_ms"]),
                "retransmissions": int(r["retransmissions"]),
                "notes": r.get("notes", ""),
            })
    return rows


def render_png_chart(rows: list[dict], out_png: str) -> None:
    W, H = 1280, 640
    img = Image.new("RGB", (W, H), (11, 17, 32))
    draw = ImageDraw.Draw(img)
    font = ImageFont.load_default()

    # Title
    draw.text((36, 20), "LAB-5 ANALISIS C3: GRAFIK P50/P95 RTT & DELIVERY RATIO (CoAP CON vs NON vs HTTP/TCP)", fill=(248, 250, 252), font=font)
    draw.text((36, 40), "Evaluasi Performa Jaringan tc netem: Skenario A (Normal), B (Delay 150ms +- 30ms), C (Loss 20% + Delay 100ms)", fill=(148, 163, 184), font=font)

    scenarios = list(dict.fromkeys(r["scenario"] for r in rows))
    protocols = list(dict.fromkeys(r["protocol"] for r in rows))
    colors = {
        "CoAP_CON": (34, 197, 94),
        "CoAP_NON": (56, 189, 248),
        "HTTP_TCP": (249, 115, 22),
    }

    # Panel 1 (Left): P50 vs P95 RTT
    p1 = (45, 95, 610, 520)
    draw.rectangle(p1, fill=(17, 24, 39), outline=(38, 52, 73), width=2)
    draw.text((65, 108), "1. Perbandingan P50 (Solid) & P95 RTT (Arsir) [ms - Lebih Rendah Lebih Baik]", fill=(226, 232, 240), font=font)

    max_rtt = max([r["p95_rtt_ms"] for r in rows] + [100.0]) * 1.15
    base_y1 = 480
    plot_h1 = 330
    x_start1 = 100
    group_w1 = 165

    for g_idx, sc in enumerate(scenarios):
        gx = x_start1 + g_idx * group_w1
        draw.text((gx + 15, base_y1 + 12), sc, fill=(203, 213, 225), font=font)
        sc_rows = {r["protocol"]: r for r in rows if r["scenario"] == sc}
        for p_idx, proto in enumerate(protocols):
            if proto not in sc_rows:
                continue
            r = sc_rows[proto]
            col = colors.get(proto, (168, 85, 247))
            bx = gx + p_idx * 42
            h95 = int((r["p95_rtt_ms"] / max_rtt) * plot_h1)
            h50 = int((r["p50_rtt_ms"] / max_rtt) * plot_h1)

            # P95 bar (darker outline/fill)
            dark_col = tuple(max(30, int(c * 0.45)) for c in col)
            draw.rectangle((bx, base_y1 - h95, bx + 30, base_y1), fill=dark_col, outline=col, width=2)
            # P50 bar (solid bright)
            draw.rectangle((bx + 4, base_y1 - h50, bx + 26, base_y1), fill=col)
            draw.text((bx, base_y1 - h95 - 14), f"{int(r['p95_rtt_ms'])}", fill=col, font=font)

    # Panel 2 (Right): Delivery Ratio (%)
    p2 = (650, 95, 1235, 520)
    draw.rectangle(p2, fill=(17, 24, 39), outline=(38, 52, 73), width=2)
    draw.text((670, 108), "2. Delivery Ratio (%) [Lebih Tinggi Lebih Andal]", fill=(226, 232, 240), font=font)

    base_y2 = 480
    plot_h2 = 330
    x_start2 = 710
    group_w2 = 165

    for pct in (0, 25, 50, 75, 100):
        yy = base_y2 - int((pct / 100.0) * plot_h2)
        draw.line((680, yy, 1210, yy), fill=(30, 41, 59), width=1)
        draw.text((654, yy - 5), f"{pct}%", fill=(148, 163, 184), font=font)

    for g_idx, sc in enumerate(scenarios):
        gx = x_start2 + g_idx * group_w2
        draw.text((gx + 15, base_y2 + 12), sc, fill=(203, 213, 225), font=font)
        sc_rows = {r["protocol"]: r for r in rows if r["scenario"] == sc}
        for p_idx, proto in enumerate(protocols):
            if proto not in sc_rows:
                continue
            r = sc_rows[proto]
            col = colors.get(proto, (168, 85, 247))
            bx = gx + p_idx * 42
            hh = int((r["delivery_pct"] / 100.0) * plot_h2)
            draw.rectangle((bx, base_y2 - hh, bx + 30, base_y2), fill=col)
            draw.text((bx - 2, base_y2 - hh - 14), f"{r['delivery_pct']:.0f}%", fill=col, font=font)

    # Legend footer
    lx = 45
    for proto in protocols:
        col = colors.get(proto, (168, 85, 247))
        draw.rectangle((lx, 555, lx + 18, 571), fill=col)
        draw.text((lx + 26, 557), proto, fill=(241, 245, 249), font=font)
        lx += 160
    draw.text((45, 590), "Catatan: Pada Panel 1, batang terang = P50 (Median RTT), batang luar gelap = P95 (95th Percentile Tail Latency).", fill=(148, 163, 184), font=font)

    img.save(out_png)


def render_html_report(rows: list[dict], out_html: str) -> None:
    rows_json = json.dumps(rows)
    table_rows = "\n".join(
        f"<tr><td><strong>{r['scenario']}</strong></td><td>{r['protocol']}</td>"
        f"<td>{r['sent']}</td><td>{r['received']}</td>"
        f"<td><strong>{r['delivery_pct']:.1f}%</strong></td>"
        f"<td>{r['p50_rtt_ms']:.2f} ms</td><td><strong>{r['p95_rtt_ms']:.2f} ms</strong></td>"
        f"<td>{r['mean_rtt_ms']:.2f} &plusmn; {r['std_rtt_ms']:.2f} ms</td>"
        f"<td>{r['retransmissions']}</td></tr>"
        for r in rows
    )

    html = f"""<!DOCTYPE html>
<html lang="id">
<head>
  <meta charset="UTF-8" />
  <title>Lab-5 Analisis C3: P50/P95 RTT &amp; Delivery Ratio</title>
  <style>
    body {{ font-family: 'Segoe UI', sans-serif; background: #0b1120; color: #f8fafc; margin: 0; padding: 24px; }}
    .wrap {{ max-width: 1200px; margin: 0 auto; display: flex; flex-direction: column; gap: 18px; }}
    .card {{ background: #111827; border: 1px solid #263449; border-radius: 14px; padding: 18px 22px; }}
    h1 {{ margin: 0 0 6px; font-size: 1.3rem; }}
    .sub {{ color: #94a3b8; font-size: 0.88rem; margin: 0; }}
    .charts {{ display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }}
    canvas {{ width: 100%; height: 320px; background: #090e1a; border-radius: 10px; border: 1px solid #1e293b; }}
    table {{ width: 100%; border-collapse: collapse; font-size: 0.85rem; }}
    th, td {{ padding: 8px 10px; border-bottom: 1px solid #1e293b; text-align: left; }}
    th {{ color: #94a3b8; background: #0f172a; }}
    .interp li {{ margin-bottom: 8px; line-height: 1.5; }}
    @media (max-width: 900px) {{ .charts {{ grid-template-columns: 1fr; }} }}
  </style>
</head>
<body>
  <div class="wrap">
    <div class="card">
      <h1>📊 Lab-5 Analisis Statistik C3 — P50/P95 RTT &amp; Delivery Ratio</h1>
      <p class="sub">Perbandingan Protokol CoAP Confirmable (CON), CoAP Non-Confirmable (NON), dan HTTP/TCP pada Skenario A, B, dan C</p>
    </div>

    <div class="charts">
      <div class="card">
        <h3>1. Grafik P50 (Median) &amp; P95 RTT (ms)</h3>
        <canvas id="rttChart" width="560" height="320"></canvas>
      </div>
      <div class="card">
        <h3>2. Grafik Delivery Ratio (%)</h3>
        <canvas id="delChart" width="560" height="320"></canvas>
      </div>
    </div>

    <div class="card">
      <h3>3. Tabel Ringkasan Statistik (Mean, Std Dev, P50, P95, Delivery Ratio)</h3>
      <table>
        <thead>
          <tr>
            <th>Skenario</th><th>Protokol</th><th>Sent</th><th>Recv</th>
            <th>Delivery Ratio</th><th>P50 RTT</th><th>P95 RTT</th><th>Mean &plusmn; SD</th><th>Retx</th>
          </tr>
        </thead>
        <tbody>{table_rows}</tbody>
      </table>
    </div>

    <div class="card">
      <h3>4. Interpretasi Perbandingan Protokol yang Valid Secara Statistik</h3>
      <ul class="interp">
        <li><strong>Mengapa memakai P50 (Median) dan P95 RTT, bukan Mean saja?</strong> Distribusi latensi jaringan pada kondisi <em>jitter</em> dan <em>packet loss</em> bersifat miring ke kanan (<em>right-skewed</em>) akibat lonjakan retransmisi (<em>exponential backoff</em>). <strong>P50</strong> merepresentasikan pengalaman tipikal tanpa terdistorsi outlier, sedangkan <strong>P95</strong> mengukur batas <em>tail latency</em> (95% paket selesai di bawah nilai ini).</li>
        <li><strong>Skenario A (Normal / Baseline):</strong> CoAP NON dan CON memiliki P50/P95 RTT sangat rendah (sub-milidetik hingga beberapa ms) dan <em>Delivery Ratio</em> 100%. HTTP/TCP sedikit lebih tinggi akibat overhead <em>TCP 3-way handshake</em> dan header teks HTTP.</li>
        <li><strong>Skenario B (Delay &amp; Jitter 150ms &plusmn; 30ms):</strong> Kedua mode CoAP mencatat P50 sekitar ~150 ms (1 RTT UDP) dan P95 mendekati ~195–210 ms sesuai distribusi normal jitter, sedangkan HTTP/TCP melonjak ke ~300+ ms karena butuh minimal 2 RTT (TCP SYN/ACK + HTTP GET/200).</li>
        <li><strong>Skenario C (Packet Loss 20% + Delay 100ms):</strong> CoAP <strong>NON</strong> kehilangan ~20% paket secara permanen (<em>Delivery Ratio</em> &approx; 80%) karena tidak ada ACK. Sebaliknya, CoAP <strong>CON</strong> tetap mempertahankan <em>Delivery Ratio</em> tinggi (~98–100%) berkat retransmisi otomatis, dengan konsekuensi <strong>P95 RTT melonjak drastis</strong> (ekor distribusi bergeser ke kanan akibat waktu tunggu timeout + retransmisi).</li>
      </ul>
    </div>
  </div>
  <script>
    const rows = {rows_json};
    const scenarios = [...new Set(rows.map(r => r.scenario))];
    const protos = [...new Set(rows.map(r => r.protocol))];
    const colors = {{ CoAP_CON: '#22c55e', CoAP_NON: '#38bdf8', HTTP_TCP: '#f97316' }};

    function drawRtt() {{
      const c = document.getElementById('rttChart');
      const ctx = c.getContext('2d');
      const maxVal = Math.max(...rows.map(r => r.p95_rtt_ms), 50) * 1.18;
      const pad = {{ t: 26, r: 20, b: 42, l: 48 }};
      const pw = c.width - pad.l - pad.r, ph = c.height - pad.t - pad.b;
      ctx.font = '11px Segoe UI';
      for (let i = 0; i <= 4; i++) {{
        const y = pad.t + (ph / 4) * i;
        ctx.strokeStyle = '#1e293b'; ctx.beginPath(); ctx.moveTo(pad.l, y); ctx.lineTo(c.width - pad.r, y); ctx.stroke();
        ctx.fillStyle = '#94a3b8'; ctx.fillText(Math.round(maxVal * (1 - i / 4)) + 'ms', 4, y + 4);
      }}
      const gw = pw / scenarios.length;
      scenarios.forEach((sc, gi) => {{
        const gx = pad.l + gi * gw + 18;
        ctx.fillStyle = '#cbd5e1'; ctx.fillText(sc, gx + 10, c.height - 12);
        protos.forEach((pr, pi) => {{
          const r = rows.find(x => x.scenario === sc && x.protocol === pr);
          if (!r) return;
          const bx = gx + pi * 38;
          const h95 = (r.p95_rtt_ms / maxVal) * ph;
          const h50 = (r.p50_rtt_ms / maxVal) * ph;
          ctx.fillStyle = colors[pr] + '44';
          ctx.strokeStyle = colors[pr];
          ctx.fillRect(bx, pad.t + ph - h95, 28, h95);
          ctx.strokeRect(bx, pad.t + ph - h95, 28, h95);
          ctx.fillStyle = colors[pr];
          ctx.fillRect(bx + 5, pad.t + ph - h50, 18, h50);
          ctx.fillText(Math.round(r.p95_rtt_ms), bx + 2, pad.t + ph - h95 - 5);
        }});
      }});
    }}

    function drawDel() {{
      const c = document.getElementById('delChart');
      const ctx = c.getContext('2d');
      const pad = {{ t: 26, r: 20, b: 42, l: 44 }};
      const pw = c.width - pad.l - pad.r, ph = c.height - pad.t - pad.b;
      ctx.font = '11px Segoe UI';
      for (let i = 0; i <= 4; i++) {{
        const y = pad.t + (ph / 4) * i;
        ctx.strokeStyle = '#1e293b'; ctx.beginPath(); ctx.moveTo(pad.l, y); ctx.lineTo(c.width - pad.r, y); ctx.stroke();
        ctx.fillStyle = '#94a3b8'; ctx.fillText((100 - i * 25) + '%', 6, y + 4);
      }}
      const gw = pw / scenarios.length;
      scenarios.forEach((sc, gi) => {{
        const gx = pad.l + gi * gw + 18;
        ctx.fillStyle = '#cbd5e1'; ctx.fillText(sc, gx + 10, c.height - 12);
        protos.forEach((pr, pi) => {{
          const r = rows.find(x => x.scenario === sc && x.protocol === pr);
          if (!r) return;
          const bx = gx + pi * 38;
          const hh = (r.delivery_pct / 100) * ph;
          ctx.fillStyle = colors[pr];
          ctx.fillRect(bx, pad.t + ph - hh, 28, hh);
          ctx.fillText(r.delivery_pct.toFixed(0) + '%', bx, pad.t + ph - hh - 5);
        }});
      }});
    }}
    drawRtt(); drawDel();
  </script>
</body>
</html>"""
    with open(out_html, "w", encoding="utf-8") as f:
        f.write(html)


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate Lab-5 C3 P50/P95 RTT & Delivery Ratio charts")
    parser.add_argument("--csv", required=True, help="Path ke CSV hasil eksperimen Lab-5")
    parser.add_argument("--out-png", default="lab5_c3_chart.png")
    parser.add_argument("--out-html", default="lab5_c3_charts.html")
    args = parser.parse_args()

    rows = load_csv(args.csv)
    render_png_chart(rows, args.out_png)
    render_html_report(rows, args.out_html)
    print(f"[OK] Grafik PNG disimpan ke {args.out_png} dan laporan visual HTML ke {args.out_html}")


if __name__ == "__main__":
    main()
