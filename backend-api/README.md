# THERMOSENSE Backend API

FastAPI untuk menerima telemetri ESP32, menampilkan dashboard, dan mengendalikan pompa lewat WebSocket.

## Menjalankan

```powershell
cd backend-api
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

Buka dashboard di `http://localhost:8000/` dan Swagger UI di `http://localhost:8000/docs`. Endpoint telemetri menerima `POST /api/v1/telemetry`; payload valid menghasilkan `201`, dan payload yang gagal validasi Pydantic menghasilkan `422`. Statistik tersedia di `GET /api/v1/stats`.

## WebSocket dan Auto-Flood Guard

Dashboard membuka `ws://<host>:8000/ws`. Klik tombol pompa mengirim `{"action":"set_pump","on":true}`. Server melakukan push event `WS-PUSH` kepada klien WebSocket lalu mengirim `ACK` kepada pengirim. Tidak ada polling untuk kendali pompa. Ringkasan dashboard memperbarui statistik setiap 5 detik.

Auto-Flood Guard membatasi permintaan telemetri per `device_id` dengan sliding window. Default 30 request per 10 detik; request lebih cepat mendapatkan HTTP `429` dan kode `AUTO_FLOOD_GUARD`. Ubah batas dengan `FLOOD_LIMIT` dan `FLOOD_WINDOW_SECONDS`.

## Verifikasi jaringan

1. Jalankan server: `uvicorn main:app --host 127.0.0.1 --port 8765`.
2. Di Wireshark, pilih interface loopback dan mulai capture dengan capture filter `tcp port 8765`. Jika memakai Windows tanpa interface loopback Wireshark, gunakan langkah PktMon di bawah.
3. Jalankan `python acceptance_capture.py --base-url http://127.0.0.1:8765`. Script mengirim data contoh Tabel 3.1, POST invalid, burst untuk Auto-Flood Guard, lalu koneksi dan perintah WebSocket.
4. Hentikan capture. Pakai display filter `tcp.port == 8765`; pilih Follow TCP Stream untuk melihat HTTP, handshake `101 Switching Protocols`, dan WebSocket Text Data `WS-PUSH` serta `ACK`.

### Capture loopback Windows dengan PktMon

Jalankan PowerShell sebagai Administrator di folder proyek:

```powershell
pktmon filter remove
pktmon filter add THERMOSENSE_API -t TCP -p 8765
pktmon start --capture --comp all --pkt-size 0 --file-name docs\thermosense-api.etl
```

Jalankan script `acceptance_capture.py`, lalu akhiri dan konversi capture:

```powershell
pktmon stop
pktmon etl2pcap docs\thermosense-api.etl --out docs\thermosense-api.pcapng
```

Buka `docs\thermosense-api.pcapng` di Wireshark dengan filter `tcp.port == 8765`. Port capture dibatasi ke port API agar trafik lain tidak ikut direkam. Handshake WebSocket harus menunjukkan status 101; isi frame setelah Upgrade dapat diperiksa lewat Follow TCP Stream atau decoder WebSocket Wireshark.

Catatan: endpoint mengendalikan state pompa logis dan mengirim event ke klien tersambung. Penggerak relay fisik memerlukan gateway/firmware yang menerima perintah tersebut.
