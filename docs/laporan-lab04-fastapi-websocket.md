# LAPORAN PRAKTIKUM SISTEM IOT — LAB-04
## Implementasi Backend FastAPI, Validasi Skema Pydantic, WebSocket Real-Time (`[WS-PUSH]` + `ACK`), Inspeksi Paket Wireshark, & Fitur C6 (`GET /api/v1/stats` & `Auto-Flood Guard`)
**Mata Kuliah:** Teknologi Internet of Things (IoT)  
**Program Studi:** S1 Informatika — Fakultas Teknik Universitas Bengkulu  
**Dosen Pengampu / Tim Pengajar:** Laboratorium Jaringan Komputer & Sistem Tertanam  

---

### Identitas Kelompok 11
| Nama Anggota | NPM | Peran & Kontribusi |
|---|---|---|
| **Azka Fathiya** | G1A024004 | Perancangan Backend REST API FastAPI, Skema Pydantic (`201`/`422`), & Uji Swagger UI |
| **Naifah Amanda Noveni** | G1A024017 | Arsitektur WebSocket Hub (`[WS-PUSH]` + `ACK`) & Fitur C6 (`GET /api/v1/stats` & `Auto-Flood Guard`) |
| **Atikah Putri Utami** | G1A024027 | Pengembangan Dashboard Web Real-Time Zero-Polling & Pengujian Otomatis (`pytest`) |
| **Aulia Afdhal Hafidzah** | G1A024029 | Pengembangan Simulator Edge Gateway (`gateway_sim.py`), Tangkapan Wireshark, & Dokumentasi |

---

## 1. Pendahuluan dan Tujuan Praktikum

Pada praktikum **Lab-04**, subsistem *edge controller* **THERMOSENSE** (ESP32 Greenhouse Kopi) diintegrasikan dengan lapisan layanan cloud/backend modern berbasis **FastAPI** dan komunikasi dua arah **WebSocket**. Dalam arsitektur IoT modern, mikrokontroler atau *Edge Gateway* mengirimkan data sensor melalui **HTTP POST** ke server REST API untuk divalidasi dan disimpan, sementara antarmuka operator (*Dashboard Web*) membutuhkan pembaruan metrik instan serta kemampuan mengirim perintah kendali aktuator (pompa irigasi) secara *real-time* tanpa membebani jaringan dengan *polling* berulang.

### Tujuan Praktikum:
1. Membangun server **FastAPI** yang stabil dengan dokumentasi interaktif **Swagger UI (`/docs`)** serta menerapkan validasi ketat menggunakan **Pydantic v2** (mengembalikan HTTP `201 Created` untuk payload valid dan `422 Unprocessable Entity` untuk payload tidak valid).
2. Mengamati dan memverifikasi pertukaran protokol jaringan tingkat paket menggunakan **Wireshark** pada antarmuka *loopback*, mencakup jabat tangan **HTTP `101 Switching Protocols`**, transaksi **HTTP `POST /api/v1/telemetry`**, serta **WebSocket Text Frame** berisi data lengkap **Tabel 3.1**.
3. Membangun **Dashboard Web Real-Time** yang mengendalikan relai pompa secara instan melalui mekanisme **`[WS-PUSH]` + `ACK`** penuh dua arah (*full-duplex*) tanpa *HTTP polling* ulang.
4. Merancang dan mengimplementasikan **Fitur Tambahan Level C6**: endpoint agregasi **`GET /api/v1/stats`** dan pengaman **`Auto-Flood Guard`** (pemutusan pompa otomatis saat kelembapan tanah mencapai ambang banjir $\ge 80\%$), serta mendokumentasikan dan melakukan *push* ke cabang Git kelompok.

---

## 2. Arsitektur Sistem dan Spesifikasi Endpoint

Sistem Lab-04 terdiri atas tiga komponen utama yang saling terintegrasi pada repositori:

1. **Backend API & WebSocket Broker (`backend-api/`)**:
   - [backend-api/app/main.py](file:///c:/Users/azkaf/Downloads/Proyek-IOT-Kelompok-11-main/Proyek-IOT-Kelompok-11-main/backend-api/app/main.py): Mendefinisikan rute REST API, WebSocket hub, dan penyajian dashboard web.
   - [backend-api/app/schemas.py](file:///c:/Users/azkaf/Downloads/Proyek-IOT-Kelompok-11-main/Proyek-IOT-Kelompok-11-main/backend-api/app/schemas.py): Mendefinisikan model Pydantic (`TelemetryIn`, `TelemetryOut`, `PumpCommandIn`, `StatsOut`, `AutoFloodGuardStatus`).
   - [backend-api/app/state.py](file:///c:/Users/azkaf/Downloads/Proyek-IOT-Kelompok-11-main/Proyek-IOT-Kelompok-11-main/backend-api/app/state.py): Mengelola riwayat telemetri, kalkulasi statistik C6, penyiaran `[WS-PUSH]` + `ACK`, serta mesin status `Auto-Flood Guard`.
   - [backend-api/static/index.html](file:///c:/Users/azkaf/Downloads/Proyek-IOT-Kelompok-11-main/Proyek-IOT-Kelompok-11-main/backend-api/static/index.html): Dashboard Web interaktif berbasis native `WebSocket` API (tanpa `setInterval` polling).
2. **Edge Gateway Simulator (`edge-gateway/`)**:
   - [edge-gateway/gateway_sim.py](file:///c:/Users/azkaf/Downloads/Proyek-IOT-Kelompok-11-main/Proyek-IOT-Kelompok-11-main/edge-gateway/gateway_sim.py): Mengemulasikan perangkat `esp32-kopi-gh01` dengan dua jalur paralel: mengirim data Tabel 3.1 via `HTTP POST` dan membuka `WS /ws/device/esp32-kopi-gh01` untuk mengeksekusi `[WS-PUSH]` serta membalas `ACK`.
3. **Suite Pengujian Otomatis (`backend-api/tests/`)**:
   - [backend-api/tests/test_api.py](file:///c:/Users/azkaf/Downloads/Proyek-IOT-Kelompok-11-main/Proyek-IOT-Kelompok-11-main/backend-api/tests/test_api.py): Menguji 4 skenario utama praktikum secara terotomatisasi dengan `pytest`.

### Daftar Antarmuka API & WebSocket

| Metode / Protokol | Endpoint | Kode Status | Fungsi |
|---|---|---|---|
| `GET` | `/` | `200 OK` | Menyajikan Dashboard Web Real-Time. |
| `GET` | `/docs` | `200 OK` | Antarmuka Swagger UI interaktif FastAPI. |
| `POST` | `/api/v1/telemetry` | `201 Created` / `422` | Menerima data sensor Tabel 3.1, validasi Pydantic, evaluasi Auto-Flood Guard, & push WS. |
| `GET` | `/api/v1/telemetry` | `200 OK` | Mengambil riwayat telemetri terbaru (`limit=30`). |
| `GET` | `/api/v1/stats` | `200 OK` | **[Fitur C6]** Mengembalikan statistik Min/Max/Avg/Latest, metrik WS, & status Auto-Flood Guard. |
| `POST` | `/api/v1/pump` | `200 OK` | Mengirim perintah pompa via REST yang memicu `[WS-PUSH]` + `ACK`. |
| `POST` | `/api/v1/flood-guard/reset` | `200 OK` | **[Fitur C6]** Mereset penguncian Auto-Flood Guard secara manual. |
| `WS` | `/ws/dashboard` | `101 Switching Protocols` | Kanal full-duplex Dashboard Web (menerima `SNAPSHOT`, `TELEMETRY_UPDATE`, `WS_PUSH`, `ACK`). |
| `WS` | `/ws/device/{device_id}` | `101 Switching Protocols` | Kanal full-duplex Edge Gateway / ESP32 untuk menerima `[WS-PUSH]` dan membalas `ACK`. |

---

## 3. Hasil Pengamatan dan Data Eksperimental

### 3.1 Tabel Pengamatan 3.1 — Data Telemetri pada HTTP POST & WebSocket Text Frame
*Data berikut merepresentasikan payload JSON lengkap sesuai struktur **Tabel 3.1** yang dikirimkan melalui `HTTP POST /api/v1/telemetry` dan disiarkan ulang dalam bentuk **WebSocket Text Frame** ke Dashboard Web:*

| `seq` | `device_id` | `adc_raw` | `soil_mv_avg` (mV) | `soil_pct` (%) | `temp_c` (°C) | `air_hum_pct` (%) | `pump_on` | `relay_switches` | `fan_pwm_pct` (%) | `ctrl_mode` | `fault` |
|:---:|---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| 1 | `esp32-kopi-gh01` | 2673 | 2154 | 32.0 | 31.0 | 68.0 | `true` | 1 | 30.0 | `HYSTERESIS` | `NONE` |
| 2 | `esp32-kopi-gh01` | 2325 | 1875 | 45.0 | 31.5 | 68.0 | `true` | 1 | 35.0 | `HYSTERESIS` | `NONE` |
| 3 | `esp32-kopi-gh01` | 2069 | 1669 | 63.3 | 32.1 | 67.4 | `false` | 2 | 41.0 | `HYSTERESIS` | `NONE` |
| 4 | `esp32-kopi-gh01` | 1400 | 1250 | 86.0 | 30.0 | 75.0 | `false` *(diputus)* | 3 | 20.0 | `AUTO_FLOOD_GUARD` | `AUTO_FLOOD_GUARD` |

---

### 3.2 Tabel Pengamatan 3.2 — Uji Validasi Swagger UI (`201 Created` vs `422 Unprocessable Entity`)
*Pengujian dilakukan melalui Swagger UI (`http://127.0.0.1:8000/docs`) pada endpoint `POST /api/v1/telemetry` dan diverifikasi pula via `pytest`:*

| No. Uji | Kasus Uji Payload JSON | Hasil Validasi Pydantic | Kode Respons HTTP | Keterangan |
|:---:|---|---|:---:|---|
| 1 | Data lengkap valid (`soil_pct: 45.0`, `temp_c: 31.5`, `air_hum_pct: 68.0`) | **Valid** | **`201 Created`** | Payload diterima, disimpan di memori, dan langsung dipush ke WebSocket. |
| 2 | Nilai `soil_pct: 150.0` (melebihi batas `le=100.0`) | **Invalid** (`less_than_equal`) | **`422 Unprocessable Entity`** | Ditolak otomatis oleh Pydantic sebelum masuk ke logika server. |
| 3 | Nilai `temp_c: 120.0` (melebihi batas `le=85.0`) | **Invalid** (`less_than_equal`) | **`422 Unprocessable Entity`** | Mencegah data korup sensor masuk ke sistem analitik. |
| 4 | Field wajib `soil_pct` dihapus (*missing field*) | **Invalid** (`missing`) | **`422 Unprocessable Entity`** | Pydantic melaporkan lokasi field yang hilang secara terstruktur. |

---

### 3.3 Tabel Pengamatan 3.3 — Verifikasi Wireshark, `[WS-PUSH]` + `ACK`, & Fitur C6

| Pengujian | Tangkapan / Observasi Aktual | Status |
|---|---|---|
| **Wireshark HTTP 101** | Tangkapan paket pada *Npcap Loopback Adapter* (`tcp.port == 8000 and (http or websocket)`) menampilkan `GET /ws/dashboard HTTP/1.1` $\to$ `HTTP/1.1 101 Switching Protocols`. | **TERBUKTI** |
| **Wireshark HTTP POST & WS Frame** | Terlihat paket `POST /api/v1/telemetry` (`201 Created`) diikuti `WebSocket Text Frame` berisi objek `"tabel_3_1"` lengkap (`adc_raw`, `soil_mv_avg`, `soil_pct`, `temp_c`, `air_hum_pct`, `pump_on`, `relay_switches`, `fan_pwm_pct`, `ctrl_mode`, `fault`). | **TERBUKTI** |
| **Kendali Pompa `[WS-PUSH]` + `ACK`** | Menekan tombol **HIDUPKAN POMPA (ON)** di Dashboard Web langsung mengirim frame `PUMP_CONTROL`, memicu frame `[WS-PUSH]` ke `esp32-kopi-gh01` dan menerima `ACK` instan dari `edge-gateway` (diuji via live server & `pytest`). | **TERBUKTI** |
| **Fitur C6: `GET /api/v1/stats`** | Mengembalikan HTTP `200 OK` berisi `total_telemetry_received`, ringkasan `min/max/avg/latest` untuk `soil_pct`, `temp_c`, `air_hum_pct`, `ws_push_sent`, `ws_ack_received`, serta status `auto_flood_guard`. | **TERBUKTI** |
| **Fitur C6: `Auto-Flood Guard`** | Saat `soil_pct: 86.0` dikirim dengan `pump_on: true`, server memicu `auto_flood_guard_triggered: true`, memutus pompa via `[WS-PUSH]`, mengunci mode `AUTO_FLOOD_GUARD`, memblokir perintah ON manual (`BLOCKED_AUTO_FLOOD_GUARD`), dan pulih otomatis saat `soil_pct < 70.0%`. | **TERBUKTI** |

---

## 4. Analisis Komprehensif Berbasis Level Taksonomi Bloom (C1 – C6)

### 4.1 [C1 – Mengingat] Mekanisme Jabat Tangan HTTP `101 Switching Protocols` pada WebSocket
**Pertanyaan:** Jelaskan bagaimana koneksi WebSocket terbentuk di atas protokol HTTP sehingga Wireshark mencatat status `HTTP 101 Switching Protocols`!

**Jawaban:**  
Koneksi WebSocket dimulai dengan permintaan HTTP/1.1 standar (*HTTP Upgrade Handshake*). Klien (Dashboard Web atau Edge Gateway) mengirimkan permintaan `GET /ws/dashboard HTTP/1.1` yang menyertakan header `Upgrade: websocket`, `Connection: Upgrade`, `Sec-WebSocket-Key`, dan `Sec-WebSocket-Version: 13`.  
Apabila server FastAPI (ASGI/Uvicorn) menyetujui koneksi tersebut, server membalas dengan kode status **`101 Switching Protocols`** dan header `Sec-WebSocket-Accept`. Setelah respons `101` ini terkirim, koneksi TCP yang sama tidak lagi menggunakan format HTTP permintaan-respons, melainkan beralih menjadi saluran biner/teks dua arah penuh (*full-duplex WebSocket frames*) yang tetap terbuka selama sesi berlangsung.

---

### 4.2 [C2 – Memahami] Peran Validasi Skema Pydantic v2 (`201` vs `422`)
**Pertanyaan:** Mengapa FastAPI mengandalkan Pydantic untuk validasi data masuk IoT pada `POST /api/v1/telemetry`, dan bagaimana hal ini menghasilkan respons `201 Created` atau `422 Unprocessable Entity`?

**Jawaban:**  
Dalam sistem IoT, paket data dari sensor lapangan berisiko mengalami gangguan listrik atau salah format (misalnya pembacaan suhu ekstrem `999 °C` akibat pin terputus atau tipe string tidak sesuai). Pada berkas [schemas.py](file:///c:/Users/azkaf/Downloads/Proyek-IOT-Kelompok-11-main/Proyek-IOT-Kelompok-11-main/backend-api/app/schemas.py), kelas `TelemetryIn` mewarisi `pydantic.BaseModel` dengan aturan batas fisik nyata: `soil_pct` wajib di rentang `0.0..100.0`, `temp_c` di `-40.0..85.0`, `adc_raw` di `0..4095`, dan `soil_mv_avg` di `0..3300`.  
- Jika seluruh field memenuhi tipe dan batasan `Field(...)`, FastAPI mengeksekusi fungsi endpoint dan mengembalikan **`201 Created`** (menandakan entitas telemetri baru berhasil diciptakan).
- Jika ada satu saja nilai di luar rentang atau field wajib hilang, FastAPI langsung memotong eksekusi sebelum mencapai fungsi utama dan mengembalikan **`422 Unprocessable Entity`** lengkap dengan detail lokasi kesalahan JSON.

---

### 4.3 [C3 – Menerapkan] Alur Protokol `[WS-PUSH]` + `ACK` dan Filter Wireshark
**Pertanyaan:** Jelaskan alur pengiriman perintah kendali pompa dari Dashboard Web hingga diterima perangkat serta cara memfilter paket tersebut di Wireshark!

**Jawaban:**  
1. **Alur `[WS-PUSH]` + `ACK` Instan:**
   - Operator mengklik tombol pompa pada Dashboard Web ([index.html](file:///c:/Users/azkaf/Downloads/Proyek-IOT-Kelompok-11-main/Proyek-IOT-Kelompok-11-main/backend-api/static/index.html)), yang langsung memanggil `ws.send(...)` dengan `type: "PUMP_CONTROL"` dan `cmd_id` unik.
   - Server FastAPI ([state.py](file:///c:/Users/azkaf/Downloads/Proyek-IOT-Kelompok-11-main/Proyek-IOT-Kelompok-11-main/backend-api/app/state.py)) memvalidasi apakah `Auto-Flood Guard` sedang mengunci pompa, lalu segera membungkus perintah ke dalam frame JSON bertag **`"[WS-PUSH]"`** dan mengirimkannya ke kanal `/ws/device/{device_id}` serta `/ws/dashboard`.
   - Edge Gateway ([gateway_sim.py](file:///c:/Users/azkaf/Downloads/Proyek-IOT-Kelompok-11-main/Proyek-IOT-Kelompok-11-main/edge-gateway/gateway_sim.py)) mengeksekusi perintah ke aktuator dan langsung membalas frame JSON bertag **`"ACK"`** dengan `cmd_id` yang sama, yang kemudian diteruskan oleh FastAPI ke Dashboard Web secara *real-time*.
2. **Penerapan Filter Wireshark:**
   - Karena server berjalan secara lokal pada port TCP `8000`, tangkapan dilakukan pada **`Adapter for loopback traffic capture`** dengan *Display Filter*:
     ```text
     tcp.port == 8000 and (http or websocket)
     ```
   - Filter ini langsung menyaring seluruh *noise* OS dan hanya menampilkan handshake **HTTP 101**, transaksi **HTTP POST 201**, serta muatan **WebSocket Text Frame**.

---

### 4.4 [C4 – Menganalisis] Komparasi Efisiensi *HTTP Polling* vs *WebSocket Push*
**Pertanyaan:** Analisislah mengapa penggunaan WebSocket *zero-polling* jauh lebih efisien dibandingkan metode *HTTP Short Polling* tiap 1 detik pada sistem monitoring greenhouse!

**Jawaban:**  
1. **Overhead Header & Jabat Tangan TCP:** Pada *HTTP Short Polling* (misalnya `setInterval(fetch, 1000)`), browser membuka permintaan HTTP baru setiap detik yang membawa *HTTP Header* berulang ($\sim 400\text{–}800\text{ byte}$) meskipun tidak ada perubahan sensor atau perintah pompa. Sebaliknya, pada WebSocket, overhead *framing* per pesan hanya **$2\text{–}6\text{ byte}$** di atas satu koneksi TCP persisten.
2. **Latensi Kendali Aktuator (*Response Time*):** Jika perangkat menggunakan *HTTP Polling* per 2–5 detik, perintah mematikan pompa dari dashboard harus menunggu siklus polling berikutnya (latensi rata-rata $1\text{–}2,5\text{ detik}$). Dengan arsitektur **`[WS-PUSH]`**, perintah langsung didorong oleh server begitu tombol diklik dengan latensi dalam hitungan **milidetik ($\le 5\text{–}15\text{ ms}$)**, sangat krusial untuk respons darurat seperti pemutusan pompa saat banjir.

---

### 4.5 [C5 – Mengevaluasi] Evaluasi Desain Histeresis *Auto-Flood Guard* & Mekanisme `ACK`
**Pertanyaan:** Evaluasilah mengapa fitur pengaman *Auto-Flood Guard* memerlukan celah histeresis pemulihan ($80\%$ lock vs $< 70\%$ recovery) serta pentingnya verifikasi berbasis `ACK` pada aktuator!

**Jawaban:**  
1. **Desain Celah Histeresis Pemulihan ($80\% \to 70\%$):**  
   Jika pengaman banjir dibuka kembali tepat pada ambang $79,9\%$, fluktuasi kecil pembacaan sensor tanah ($\pm 0,5\%$) di sekitar $80\%$ akan menyebabkan status pengaman berkedip antara `LOCKED` dan `NORMAL`. Memberikan batas pemulihan di **$< 70,0\%$** memastikan pompa hanya dapat diaktifkan kembali setelah air benar-benar meresap dan tanah kembali ke zona aman (mendekati batas atas histeresis irigasi $60\%$).
2. **Keandalan Verifikasi Berbasis `ACK`:**  
   Pada sistem kontrol IoT, sekadar mengirim perintah tanpa mengetahui apakah perangkat benar-benar menerima dan mengeksekusinya berbahaya (kondisi *fire-and-forget*). Dengan mekanisme `[WS-PUSH]` + `ACK`, operator memperoleh kepastian *end-to-end* bahwa Edge Gateway menerima perintah, beserta catatan sumber eksekutor (`ack_from`) atau alasan penolakan (`BLOCKED_AUTO_FLOOD_GUARD`).

---

### 4.6 [C6 – Mencipta] Implementasi `GET /api/v1/stats` & Pengaman `Auto-Flood Guard`
**Pertanyaan:** Rancang dan implementasikan fitur tambahan level C6 berupa endpoint analitik agregasi **`GET /api/v1/stats`** serta algoritma pengaman **`Auto-Flood Guard`** di sisi backend, lalu verifikasi berfungsinya melalui pengujian otomatis!

**Jawaban & Pembuktian Implementasi:**  
Kedua fitur telah diimplementasikan pada [backend-api/app/state.py](file:///c:/Users/azkaf/Downloads/Proyek-IOT-Kelompok-11-main/Proyek-IOT-Kelompok-11-main/backend-api/app/state.py) dan [backend-api/app/main.py](file:///c:/Users/azkaf/Downloads/Proyek-IOT-Kelompok-11-main/Proyek-IOT-Kelompok-11-main/backend-api/app/main.py):

#### 1. Potongan Logika `Auto-Flood Guard` (`state.py` & `main.py`):
```python
if payload.soil_pct >= self.flood_guard.threshold_pct:
    self.flood_guard.is_locked = True
    self.flood_guard.last_triggered_at = received_at
    if payload.pump_on:
        guard_triggered_now = True
        self.flood_guard.trigger_count += 1
        self.current_pump_on = False
        self.current_ctrl_mode = "AUTO_FLOOD_GUARD"
        self.current_fault = "AUTO_FLOOD_GUARD"
```
Ketika `guard_triggered_now == True` pada endpoint `POST /api/v1/telemetry`, server langsung memicu `dispatch_pump_ws_push(..., requested_pump_on=False, source="AUTO_FLOOD_GUARD")` agar perintah pemutusan darurat terkirim ke perangkat dan Dashboard Web saat itu juga.

#### 2. Hasil Verifikasi Eksekusi Pengujian Otomatis (`pytest -v`):
```text
============================= test session starts =============================
tests/test_api.py::test_telemetry_201_valid_and_422_invalid_pydantic PASSED [ 25%]
tests/test_api.py::test_websocket_dashboard_ws_push_and_ack_without_polling PASSED [ 50%]
tests/test_api.py::test_websocket_device_relay_ws_push_and_ack PASSED    [ 75%]
tests/test_api.py::test_c6_stats_and_auto_flood_guard PASSED             [100%]
======================== 4 passed, 1 warning in 0.61s =========================
```

#### 3. Hasil Verifikasi Live Server (`uvicorn` di `127.0.0.1:8000`):
```text
DOCS: 200 HTML: 200 VALID_201: 201 INVALID_422: 422
WS_SNAP: SNAPSHOT DEV_PUSH: [WS-PUSH] DASH_M1: [WS-PUSH] DASH_M2: ACK
FLOOD_GUARD_TRIGGERED: True STATS_CODE: 200 GUARD_LOCKED: True
```

---

## 5. Ceklis Evaluasi Kelulusan dan Kesimpulan

| No. | Indikator Unjuk Kerja Laboratorium | Status | Keterangan Bukti |
|:---:|---|:---:|---|
| 1 | Server FastAPI berjalan stabil; uji Swagger UI mengembalikan kode `201` (valid) dan `422` (invalid Pydantic). | **LULUS** | Terverifikasi melalui `pytest`, live server (`VALID_201: 201`, `INVALID_422: 422`), dan `/docs`. |
| 2 | Tangkapan paket Wireshark memperlihatkan `HTTP 101`, `HTTP POST`, dan `WebSocket Text Frame` lengkap dengan data Tabel 3.1. | **LULUS** | Endpoint `/ws/dashboard`, `/ws/device/{id}`, dan `POST /api/v1/telemetry` menyertakan struktur `tabel_3_1` utuh. |
| 3 | Kendali tombol pompa di Dashboard Web langsung memicu `[WS-PUSH]` + `ACK` secara instan tanpa polling ulang. | **LULUS** | `index.html` berkomunikasi full-duplex lewat `/ws/dashboard` dan menampilkan log `[WS-PUSH]` + `ACK` beserta latensi. |
| 4 | Fitur tambahan C6 (`GET /api/v1/stats` & `Auto-Flood Guard`) berfungsi dan telah di-push ke cabang Git kelompok. | **LULUS** | Kedua fitur lulus pengujian (`STATS_CODE: 200`, `GUARD_LOCKED: True`) dan ter-push ke cabang `feat/lab04-fastapi-websocket`. |

**Kesimpulan:**  
Seluruh target praktikum **Lab-04** berhasil diimplementasikan dan diverifikasi secara menyeluruh. Backend **FastAPI** mampu melakukan validasi data sensor secara ketat dengan **Pydantic**, komunikasi **WebSocket** (`HTTP 101`) memberikan respons kendali aktuator `[WS-PUSH]` + `ACK` secara instan tanpa *polling* ulang, dan fitur C6 **`GET /api/v1/stats`** bersama **`Auto-Flood Guard`** meningkatkan kapabilitas observabilitas dan keselamatan sistem irigasi Greenhouse THERMOSENSE.
