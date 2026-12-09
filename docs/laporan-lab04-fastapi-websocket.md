# LAPORAN & PANDUAN PRAKTIKUM — LAB-04 (FASTAPI, PYDANTIC, WEBSOCKET & WIRESHARK)
## Sistem Backend Real-Time, Validasi Skema, & Pengaman Banjir C6 — THERMOSENSE Kelompok 11

**Mata Kuliah:** Teknologi Internet of Things (IoT)  
**Program Studi:** S1 Informatika — Fakultas Teknik Universitas Bengkulu  

---

### Identitas Kelompok 11
| Nama Anggota | NPM |
|---|---|
| **Azka Fathiya** | G1A024004 |
| **Naifah Amanda Noveni** | G1A024017 |
| **Atikah Putri Utami** | G1A024027 |
| **Aulia Afdhal Hafidzah** | G1A024029 |

---

## 1. Arsitektur Modul Lab-04

1. **`backend-api/app/main.py` & `app/state.py` & `app/schemas.py`**
   - REST API berbasis **FastAPI** + validasi **Pydantic v2** (`POST /api/v1/telemetry` -> `201 Created` jika valid, `422 Unprocessable Entity` jika melanggar tipe/batas nilai).
   - **WebSocket Hub** (`/ws/dashboard` & `/ws/device/{device_id}`) melakukan upgrade **HTTP 101 Switching Protocols** untuk komunikasi dua arah instan tanpa *polling* ulang.
   - **Fitur C6 (`GET /api/v1/stats`)**: Endpoint agregasi statistik Min/Max/Avg/Latest serta penghitung frame `[WS-PUSH]` & `ACK`.
   - **Fitur C6 (`Auto-Flood Guard`)**: Jika kelembapan tanah mencapai $\ge 80.0\%$ saat pompa menyala (atau saat tombol ON ditekan di dashboard), server otomatis mengunci pompa tetap `OFF`, memicu frame `[WS-PUSH]` pemutusan darurat, dan memblokir perintah ON manual hingga kelembapan turun di bawah batas aman ($< 70.0\%$) atau di-reset operator.
2. **`backend-api/static/index.html`**
   - **Dashboard Web Real-Time** yang tersaji langsung di `http://127.0.0.1:8000/` dengan kontrol pompa **ON / OFF / Toggle** yang langsung memicu **`[WS-PUSH]` + `ACK`** via WebSocket tanpa `setInterval`/polling ulang.
3. **`edge-gateway/gateway_sim.py`**
   - Simulator Edge Gateway ESP32 (`esp32-kopi-gh01`) yang terhubung via WebSocket (HTTP 101), mengirimkan data **Tabel 3.1** via `HTTP POST /api/v1/telemetry`, dan membalas perintah `[WS-PUSH]` dengan frame `ACK`.

---

## 2. Panduan Pengujian & Verifikasi 4 Indikator Kelulusan

### Langkah A: Jalankan Server FastAPI & Edge Gateway
1. Buka Terminal 1 (PowerShell) di folder proyek, jalankan Backend FastAPI:
   ```powershell
   .\backend-api\run_server.ps1
   ```
2. Buka Terminal 2 (PowerShell), jalankan Edge Gateway Simulator:
   ```powershell
   .\edge-gateway\run_gateway.ps1
   ```
   *(Opsional untuk uji demo banjir C6 otomatis: `.\edge-gateway\run_gateway.ps1 -FloodDemo`)*

---

### Indikator 1: Uji Swagger UI (`201` Valid & `422` Invalid Pydantic)
Buka browser ke **`http://127.0.0.1:8000/docs`**, pilih endpoint **`POST /api/v1/telemetry`** -> **Try it out**:

1. **Uji Valid (Harus mengembalikan HTTP `201 Created`):**
   ```json
   {
     "device_id": "esp32-kopi-gh01",
     "seq": 10,
     "adc_raw": 2325,
     "soil_mv_avg": 1875,
     "soil_pct": 45.0,
     "temp_c": 31.5,
     "air_hum_pct": 68.0,
     "pump_on": true,
     "relay_switches": 1,
     "fan_pwm_pct": 35.0,
     "ctrl_mode": "HYSTERESIS",
     "fault": "NONE"
   }
   ```
2. **Uji Invalid Pydantic (Harus mengembalikan HTTP `422 Unprocessable Entity`):**
   Ubah `"soil_pct": 150.0` (di luar batas `0..100`) atau `"temp_c": 999.0` (di luar batas `-40..85`). FastAPI/Pydantic otomatis menolak dengan status **`422`**.

---

### Indikator 2: Tangkapan Paket Wireshark (`HTTP 101`, `HTTP POST`, & `WebSocket Text Frame` Tabel 3.1)
1. Buka **Wireshark** dan pilih antarmuka **`Adapter for loopback traffic capture` (Npcap Loopback Adapter)**.
2. Masukkan *Display Filter*:
   ```text
   tcp.port == 8000 and (http or websocket)
   ```
3. Buka Dashboard (`http://127.0.0.1:8000/`) dan pastikan `gateway_sim.py` berjalan, lalu tekan tombol pompa di Dashboard:
   - **`HTTP 101 Switching Protocols`**: Terlihat saat browser membuka `/ws/dashboard` dan gateway membuka `/ws/device/esp32-kopi-gh01`.
   - **`HTTP POST /api/v1/telemetry`**: Terlihat setiap gateway mengirim payload sensor dan server membalas `HTTP/1.1 201 Created`.
   - **`WebSocket Text Frame`**: Klik paket WebSocket -> lihat JSON payload berisi data lengkap **Tabel 3.1** (`seq`, `adc_raw`, `soil_mv_avg`, `soil_pct`, `temp_c`, `air_hum_pct`, `pump_on`, `relay_switches`, `fan_pwm_pct`, `ctrl_mode`, `fault`) serta frame **`[WS-PUSH]`** dan **`ACK`**.

---

### Indikator 3: Kendali Pompa Dashboard Web (`[WS-PUSH]` + `ACK` Tanpa Polling Ulang)
1. Buka **`http://127.0.0.1:8000/`** (pastikan badge kanan atas berwarna hijau: **`WS Terhubung (HTTP 101)`**).
2. Klik tombol **HIDUPKAN POMPA (ON)** atau **MATIKAN POMPA (OFF)**.
3. Pada panel **Log Real-Time WebSocket**, akan langsung muncul seketika (dalam hitungan milidetik):
   - `[WS-PUSH] Perintah Pompa HIDUP (ON) dikirim instan ke esp32-kopi-gh01`
   - `[WS-PUSH] + ACK: Edge Gateway mengeksekusi pompa HIDUP (ON)`

---

### Indikator 4: Fitur Tambahan C6 (`GET /api/v1/stats` & `Auto-Flood Guard`)
1. **Uji `GET /api/v1/stats`**: Buka `http://127.0.0.1:8000/api/v1/stats` atau jalankan di Swagger UI untuk melihat statistik agregasi (`min`, `max`, `avg`, `latest`), jumlah `[WS-PUSH]`/`ACK`, dan status `auto_flood_guard`.
2. **Uji `Auto-Flood Guard`**: Kirim payload `POST /api/v1/telemetry` dengan `"soil_pct": 85.0` dan `"pump_on": true`. Server otomatis memicu proteksi banjir (`auto_flood_guard_triggered: true`), memutus pompa via `[WS-PUSH]`, dan menolak klik tombol **HIDUPKAN POMPA (ON)** di dashboard hingga kelembapan turun di bawah `70%` atau tombol **Reset Auto-Flood Guard** ditekan.
