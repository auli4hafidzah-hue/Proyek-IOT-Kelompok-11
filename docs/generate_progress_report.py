"""Build the THERMOSENSE backend progress PDF; requires ReportLab."""
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

OUT = Path(__file__).with_name("laporan-progres-backend-minggu-04.pdf")
FONTS = Path(r"C:\Windows\Fonts")
pdfmetrics.registerFont(TTFont("Arial", str(FONTS / "arial.ttf")))
pdfmetrics.registerFont(TTFont("Arial-Bold", str(FONTS / "arialbd.ttf")))
pdfmetrics.registerFont(TTFont("Arial-Italic", str(FONTS / "ariali.ttf")))
pdfmetrics.registerFontFamily("Arial", normal="Arial", bold="Arial-Bold", italic="Arial-Italic", boldItalic="Arial-Bold")

GREEN = colors.HexColor("#174D38")
PALE = colors.HexColor("#EAF4EE")
TEXT = colors.HexColor("#1E293B")
MUTED = colors.HexColor("#52645D")
LINE = colors.HexColor("#D8E2DC")
styles = getSampleStyleSheet()
styles.add(ParagraphStyle(name="TitleX", fontName="Arial-Bold", fontSize=23, leading=27, textColor=GREEN, spaceAfter=5))
styles.add(ParagraphStyle(name="SubX", fontName="Arial", fontSize=11, leading=15, textColor=MUTED, spaceAfter=14))
styles.add(ParagraphStyle(name="EyebrowX", fontName="Arial-Bold", fontSize=8.5, leading=11, textColor=GREEN, spaceAfter=5))
styles.add(ParagraphStyle(name="SectionX", fontName="Arial-Bold", fontSize=14, leading=18, textColor=GREEN, spaceBefore=13, spaceAfter=7, keepWithNext=True))
styles.add(ParagraphStyle(name="SubsectionX", fontName="Arial-Bold", fontSize=10.5, leading=14, textColor=GREEN, spaceBefore=9, spaceAfter=4, keepWithNext=True))
styles.add(ParagraphStyle(name="BodyX", fontName="Arial", fontSize=9.2, leading=13, textColor=TEXT, spaceAfter=6))
styles.add(ParagraphStyle(name="SmallX", fontName="Arial", fontSize=8, leading=10.5, textColor=MUTED))
styles.add(ParagraphStyle(name="CellX", fontName="Arial", fontSize=7.7, leading=9.8, textColor=TEXT))
styles.add(ParagraphStyle(name="HeadX", fontName="Arial-Bold", fontSize=7.8, leading=9.8, textColor=colors.white))
styles.add(ParagraphStyle(name="CodeX", fontName="Courier", fontSize=7, leading=9.5, textColor=GREEN, backColor=PALE, borderPadding=7, spaceBefore=3, spaceAfter=8))
styles.add(ParagraphStyle(name="SummaryX", fontName="Arial", fontSize=9, leading=13, textColor=TEXT, backColor=PALE, borderColor=GREEN, borderWidth=0, borderPadding=9, spaceBefore=8, spaceAfter=10))

def p(text, style="BodyX"):
    return Paragraph(text, styles[style])

def decorate(canvas, doc):
    canvas.saveState()
    w, h = A4
    canvas.setStrokeColor(GREEN)
    canvas.setLineWidth(2.5)
    canvas.line(doc.leftMargin, h - 12 * mm, w - doc.rightMargin, h - 12 * mm)
    canvas.setFont("Arial", 7.5)
    canvas.setFillColor(MUTED)
    canvas.drawString(doc.leftMargin, 9 * mm, "THERMOSENSE  |  Laporan Progres Backend")
    canvas.drawRightString(w - doc.rightMargin, 9 * mm, f"Halaman {doc.page}")
    canvas.restoreState()

def make_table(rows, widths, header=True):
    t = Table(rows, colWidths=widths, repeatRows=1 if header else 0, hAlign="LEFT")
    commands = [("VALIGN", (0,0),(-1,-1),"TOP"),("GRID",(0,0),(-1,-1),0.45,LINE),
                ("LEFTPADDING",(0,0),(-1,-1),6),("RIGHTPADDING",(0,0),(-1,-1),6),
                ("TOPPADDING",(0,0),(-1,-1),6),("BOTTOMPADDING",(0,0),(-1,-1),6)]
    if header:
        commands.append(("BACKGROUND",(0,0),(-1,0),GREEN))
        for row in range(1,len(rows)):
            if row % 2 == 0: commands.append(("BACKGROUND",(0,row),(-1,row),colors.HexColor("#F6FAF7")))
    t.setStyle(TableStyle(commands))
    return t

doc = SimpleDocTemplate(str(OUT), pagesize=A4, rightMargin=18*mm, leftMargin=18*mm,
                        topMargin=20*mm, bottomMargin=16*mm,
                        title="Laporan Progres Integrasi Backend THERMOSENSE",
                        author="Kelompok 11 — S1 Informatika UNIB")
W = A4[0] - doc.leftMargin - doc.rightMargin
story = [p("LAPORAN PROGRES PROYEK INTERNET OF THINGS","EyebrowX"),
         p("Integrasi Backend THERMOSENSE","TitleX"),
         p("API FastAPI, kendali pompa WebSocket, Auto-Flood Guard, dan verifikasi jaringan","SubX")]

meta = [[p("Kelompok","CellX"),p("11 — S1 Informatika, Fakultas Teknik, Universitas Bengkulu","CellX")],
        [p("Mata Kuliah","CellX"),p("Teknologi Internet of Things","CellX")],
        [p("Tanggal","CellX"),p("9 Desember 2026","CellX")],
        [p("Ruang lingkup","CellX"),p("Empat indikator progres server, jaringan, dashboard real-time, dan fitur C6","CellX")]]
mt = Table(meta,colWidths=[32*mm,W-32*mm])
mt.setStyle(TableStyle([("VALIGN",(0,0),(-1,-1),"TOP"),("LINEBELOW",(0,0),(-1,-1),0.4,LINE),
                        ("LEFTPADDING",(0,0),(-1,-1),4),("RIGHTPADDING",(0,0),(-1,-1),4),
                        ("TOPPADDING",(0,0),(-1,-1),5),("BOTTOMPADDING",(0,0),(-1,-1),5),
                        ("FONTNAME",(0,0),(0,-1),"Arial-Bold")]))
story += [mt,Spacer(1,9),p("<b>Ringkasan.</b> Fitur API, validasi Pydantic, WebSocket push/ACK, endpoint statistik, dan Auto-Flood Guard telah diimplementasikan serta diuji pada server lokal. Koneksi WebSocket nyata dan pengiriman data contoh Tabel 3.1 berhasil. Berkas capture Wireshark belum dapat dibuat karena akses PktMon ke driver ditolak dan Wireshark/TShark tidak tersedia. Push Git juga belum dilakukan karena direktori kerja tidak memiliki metadata repository atau remote kelompok.","SummaryX")]

story.append(p("Anggota Kelompok","SubsectionX"))
members = [[p("Nama","HeadX"),p("NIM","HeadX")],
           [p("Azka Fathiya","CellX"),p("G1A024004","CellX")],
           [p("Naifah Amanda Noveni","CellX"),p("G1A024017","CellX")],
           [p("Atikah Putri Utami","CellX"),p("G1A024027","CellX")],
           [p("Aulia Afdhal Hafidzah","CellX"),p("G1A024029","CellX")]]
story.append(make_table(members,[W*.68,W*.32]))

story.append(p("1. Ringkasan Status Empat Indikator","SectionX"))
status = [[p("No.","HeadX"),p("Indikator","HeadX"),p("Status","HeadX"),p("Hasil dan batas verifikasi","HeadX")],
 [p("1","CellX"),p("FastAPI dan validasi Swagger/Pydantic","CellX"),p("LULUS UJI LOKAL","CellX"),p("POST valid 201, invalid 422; Swagger 200 dan health 200. Uji fungsional singkat, belum uji stabilitas jangka panjang.","CellX")],
 [p("2","CellX"),p("HTTP 101, POST, WebSocket Text Frame","CellX"),p("BUKTI CAPTURE TERTUNDA","CellX"),p("POST dan koneksi WebSocket nyata berhasil; WS-PUSH serta ACK diterima. File PCAPNG/screenshot Wireshark belum dibuat.","CellX")],
 [p("3","CellX"),p("Kontrol pompa dashboard tanpa polling","CellX"),p("FITUR TERIMPLEMENTASI","CellX"),p("Dashboard memakai WebSocket; backend broadcast WS-PUSH dan membalas ACK. Relay fisik belum terhubung ke gateway.","CellX")],
 [p("4","CellX"),p("GET /api/v1/stats, Auto-Flood Guard, push Git","CellX"),p("FITUR LULUS; PUSH TERTUNDA","CellX"),p("Stats 200; 30 request diterima lalu request berikutnya 429. Push belum mungkin tanpa .git/remote.","CellX")]]
story.append(make_table(status,[9*mm,39*mm,38*mm,W-86*mm]))

story += [p("2. Hasil Implementasi dan Pengujian","SectionX"),
          p("2.1 Server FastAPI dan validasi Pydantic","SubsectionX"),
          p("Backend menyediakan <b>POST /api/v1/telemetry</b> dengan validasi tipe, field wajib, rentang sensor, dan field tambahan. Swagger tersedia pada <b>/docs</b>. Uji dilakukan melalui Uvicorn lokal.")]
endpoint = [[p("Permintaan","HeadX"),p("Diharapkan","HeadX"),p("Hasil","HeadX")],
            [p("Telemetry valid","CellX"),p("201 Created","CellX"),p("201 — sesuai","CellX")],
            [p("soil_pct=150 (di luar rentang)","CellX"),p("422 Unprocessable Entity","CellX"),p("422 — sesuai","CellX")],
            [p("GET /docs","CellX"),p("200 OK","CellX"),p("200 — Swagger tersedia","CellX")]]
story.append(make_table(endpoint,[W*.43,W*.29,W*.28]))
story += [p("2.2 Data contoh Tabel 3.1","SubsectionX"),
          p("Skrip acceptance mengirim contoh pembacaan tanah 50%, suhu 31,5 °C, dan kelembapan udara 68%:")]
story.append(p('{"device_id":"esp32-kopi-gh01", "seq":1, "adc_raw":2325, "soil_mv_avg":1875, "soil_pct":50.0, "temp_c":31.5, "air_hum_pct":68.0, "pump_on":true, "relay_switches":1, "fan_pwm_pct":34.9, "ctrl_mode":"HYSTERESIS", "fault":"NONE"}',"CodeX"))
story += [p("2.3 Kendali dashboard melalui WebSocket","SubsectionX"),
          p("Saat tombol diklik, dashboard mengirim <b>{\"action\":\"set_pump\",\"on\":true}</b>. Backend menyiarkan event <b>WS-PUSH</b> dan membalas <b>ACK</b> dengan nomor urut. Kendali tombol tidak memakai polling; statistik dashboard diperbarui terpisah setiap lima detik."),
          p("WS-PUSH  seq=1  pump_on=true<br/>ACK      seq=1  status=applied","CodeX"),
          p("Batas uji: ACK berarti backend menerima state logis pompa. Firmware ESP32 belum menerima perintah untuk menggerakkan relay fisik.","SmallX"),
          p("2.4 Stats dan Auto-Flood Guard","SubsectionX"),
          p("GET /api/v1/stats melaporkan uptime, jumlah telemetri, data terbaru, status pompa, jumlah klien WebSocket, dan statistik guard. Sliding window per device_id disetel 30 request per 10 detik. Uji lokal mendapat 30 respons 201 lalu 429 berkode AUTO_FLOOD_GUARD.")]

story += [p("3. Capture Jaringan","SectionX"),
          p("Klien WebSocket berhasil melakukan handshake dengan server dan menerima frame aplikasi. Namun bukti capture berupa file Wireshark belum berhasil disimpan pada sesi ini.")]
capture = [[p("Temuan","HeadX"),p("Keterangan","HeadX")],
           [p("Wireshark/TShark","CellX"),p("Tidak ditemukan pada PATH maupun lokasi instalasi standar.","CellX")],
           [p("PktMon","CellX"),p("Tersedia, tetapi pemeriksaan status/filter ditolak driver dengan pesan Access is denied, termasuk saat dicoba dengan eskalasi.","CellX")],
           [p("Proteksi trafik","CellX"),p("Filter port 8765 belum terpasang. Capture global tidak dijalankan karena filter aktif sistem tidak dapat diperiksa.","CellX")]]
story.append(make_table(capture,[36*mm,W-36*mm]))
story.append(p("Panduan capture serta skrip trafik ada di backend-api/README.md dan backend-api/acceptance_capture.py. Jalankan PowerShell Administrator, batasi PktMon ke TCP port 8765, jalankan skrip, hentikan capture, lalu konversi ETL ke PCAPNG. Di Wireshark gunakan tcp.port == 8765; verifikasi HTTP 101, POST, serta frame WebSocket sebelum indikator ini dinyatakan lulus."))

story += [p("4. Status Integrasi Git","SectionX"),
          p("Folder proyek tidak dikenali sebagai repository Git: direktori .git tidak ditemukan pada folder proyek maupun induknya. Remote dan cabang kelompok tidak tersedia untuk diperiksa. Fitur belum dipush; membuat repository baru tanpa remote kelompok tidak akan mengirim perubahan ke cabang yang diminta."),
          p("5. Artefak dan Tindak Lanjut","SectionX")]
for line in [
    "backend-api/main.py — FastAPI, skema telemetry, WebSocket, statistik, dan Auto-Flood Guard.",
    "backend-api/web/index.html — dashboard kontrol pompa real-time.",
    "backend-api/acceptance_capture.py — generator trafik uji HTTP/WebSocket memakai data Tabel 3.1.",
    "backend-api/README.md — panduan API, acceptance, dan capture PktMon/Wireshark.",
]: story.append(p("• " + line))
story.append(p("Agar seluruh checklist dapat ditutup:","SubsectionX"))
for line in [
    "Jalankan capture pada komputer Administrator dan simpan file PCAPNG serta screenshot Wireshark.",
    "Uji tombol langsung di browser untuk melampirkan bukti WS-PUSH dan ACK.",
    "Sambungkan backend ke gateway/firmware jika relay fisik harus bergerak.",
    "Buka checkout repository kelompok yang memiliki remote/cabang tujuan, lalu commit dan push.",
]: story.append(p("• " + line))
story += [Spacer(1,10),p("Disusun untuk dokumentasi progres Kelompok 11 — THERMOSENSE","SmallX")]
doc.build(story,onFirstPage=decorate,onLaterPages=decorate)
print(OUT)
