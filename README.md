# 🌡️ THERMOSENSE — Proyek IoT Kelompok 11
### Sistem Monitoring & Kendali Mikro-Iklim Greenhouse Berbasis ESP32

**Praktikum IoT: Laboratorium Jaringan Komputer & Sistem Tertanam — S1 Informatika FT UNIB**  
- **Minggu 1:** Toolchain PlatformIO, Simulator Wokwi, Git, & Telemetri Suhu DHT22
- **Minggu 2 (Lab-1):** GPIO Digital/Analog, ADC1, filter Moving Average, histeresis pompa, DHT22, dan PWM kipas

---

## 📋 Deskripsi Proyek
**THERMOSENSE** adalah prototipe sistem kendali dan pemantauan iklim mikro (*greenhouse*) berbasis mikrokontroler **ESP32 DevKit V1**. Sistem ini mengintegrasikan:
1. **Sensor Kelembapan Tanah (Capacitive / Potensio pada GPIO 34 ADC1):** Membaca tegangan terkalibrasi pabrik `analogReadMilliVolts()`, disaring dengan *Moving Average Filter* (N=5), dan dikonversi menggunakan *inverse linear mapping* (0%–100%).
2. **Aktuator Pompa Irigasi (Relai pada GPIO 26):** Dikendalikan menggunakan algoritma **histeresis dua ambang (35%–60%)** guna mengurangi *chattering*. Pompa menyala saat tanah kering (<35%) dan tetap pada status sebelumnya di area 35–60%, lalu mati saat kelembapan mencapai ≥60%.
3. **Sensor Suhu & Kelembapan Udara (DHT22 pada GPIO 4):** Memantau iklim lingkungan mikro.
4. **Aktuator Kipas Pendingin (LED Biru PWM pada GPIO 18):** Duty cycle meningkat proporsional terhadap suhu dari 0% pada 28°C hingga 100% pada 38°C.
5. **LED Status Pompa (GPIO 27):** Menunjukkan status logis pompa secara terpisah dari pin relay, sehingga indikator tidak terbalik meskipun relay aktif-rendah.
6. **Serial Monitor:** Menampilkan nilai sensor, status pompa/LED, dan PWM kipas pada 115200 baud.
7. **OLED SSD1306 I2C (0x3C):** Menampilkan kelembapan tanah, suhu/kelembapan udara, status pompa, dan PWM kipas.
8. **Push button (GPIO 15):** Tekan singkat untuk masuk mode manual dan men-toggle pompa; tahan 1,5 detik untuk kembali ke AUTO. OLED dan Serial Monitor menampilkan mode aktif.

---

## 🔧 Antarmuka Perangkat Keras (Pinout)

| Komponen Perangkat Keras | Pin ESP32 DevKit V1 | Mode / Fungsi | Keterangan Teknis & Keamanan |
|---|---|---|---|
| **Sensor DHT22** (Data) | **GPIO 4** | Digital I/O | Pembacaan suhu (°C) dan kelembapan (%RH) udara |
| **Soil Moisture / Potensio** | **GPIO 34** | Analog Input (ADC1_CH6) | Aman dari konflik radio Wi-Fi, pembacaan mV terkalibrasi eFuse |
| **Modul Relai Pompa** | **GPIO 26** | Digital Output | Penggerak aktuator pompa; level aktif-rendah dapat diatur di firmware |
| **LED Status Pompa + resistor 220 Ω** | **GPIO 27** | Digital Output | Menyala hanya saat status pompa ON |
| **Emulator Kipas (LED Biru + resistor 220 Ω)** | **GPIO 18** | PWM output | Tingkat PWM mengikuti suhu DHT22 |
| **OLED SSD1306** | **GPIO 21 (SDA), GPIO 22 (SCL)** | I2C, alamat `0x3C` | Menampilkan status dan pembacaan sensor |
| **Push button mode** | **GPIO 15 ke GND** | `INPUT_PULLUP`, aktif LOW | Tekan singkat: manual toggle; tahan 1,5 detik: kembali AUTO |
| **UART0 Serial** | **TX0 / RX0** | Serial Bus (115200 baud) | Menampilkan telemetri untuk diagnosis |

---

## 📁 Struktur Direktori Standar Arsitektur IoT

```
THERMOSENSE/
├── firmware/                   # Kode program mikrokontroler & simulasi
│   ├── .pio/                   # Artefak build kompilasi lokal (di-ignore Git)
│   ├── examples/               # Pustaka contoh kode praktikum
│   │   ├── lab01_blocking_nonblocking.cpp
│   │   ├── lab02_greenhouse.cpp
│   │   ├── lab03_deepsleep.cpp
│   │   └── lab03_i2c_scanner.cpp
│   ├── src/
│   │   └── main.cpp            # Pengendali greenhouse (kelembapan, pompa, DHT22, kipas)
│   ├── diagram.json            # Skematik rangkaian virtual Wokwi Lab-1
│   ├── platformio.ini          # Konfigurasi PlatformIO & library
│   └── wokwi.toml              # Pemetaan biner firmware ke simulator Wokwi
├── edge-gateway/               # Modul gateway (Edge processing)
├── backend-api/                # Layanan REST API / MQTT subscriber
├── docker/                     # Konfigurasi kontainerisasi deployment
├── docs/                       # Dokumentasi praktikum
│   └── laporan-lab01-minggu-02.md # Laporan Analisis Lengkap Lab-1 (C1-C6)
├── .gitignore                  # Berkas pengecualian Git
└── README.md                   # Panduan proyek
```

---

## 🖥️ Panduan Menjalankan Simulasi Wokwi di VS Code

Berikut adalah panduan menjalankan simulasi proyek menggunakan Wokwi di VS Code:

### Langkah 1: Pastikan Ekstensi Terpasang & Lisensi Aktif
1. Pastikan ekstensi **PlatformIO IDE** dan **Wokwi Simulator** sudah terpasang di VS Code.
2. Jika baru pertama kali menggunakan Wokwi:
   - Tekan `F1` atau `Ctrl+Shift+P`
   - Ketik dan pilih: `Wokwi: Request a New License`
   - Ikuti tautan di browser untuk mengaktifkan lisensi komunitas gratis.

### Langkah 2: Lakukan Build Firmware (Wajib!)
Simulator Wokwi membutuhkan file biner hasil kompilasi:
1. Buka folder proyek di VS Code.
2. Buka berkas `firmware/src/main.cpp`.
3. Klik ikon **Build (Centang ✓)** di bilah status bawah PlatformIO (atau buka terminal di folder `firmware` lalu jalankan `pio run`).
4. Tunggu hingga proses kompilasi berstatus `[SUCCESS]`.
   *(File `.pio/build/esp32doit-devkit-v1/firmware.bin` akan terbentuk).*

### Langkah 3: Jalankan Simulasi Wokwi
1. Buka berkas `firmware/diagram.json`.
2. Klik tombol hijau **Start Simulation (Play)** di pojok kanan atas tampilan diagram Wokwi, atau tekan `F1` lalu pilih `Wokwi: Start Simulator`.
3. Terminal **Serial Monitor Wokwi** akan otomatis terbuka dan menampilkan nilai sensor serta status pompa/LED setiap 2 detik.

---

## 📊 Contoh Keluaran Serial Monitor

```text
THERMOSENSE greenhouse controller ready
Calibration: dry=2650 mV, wet=1100 mV; pump ON < 35%, OFF >= 60%
[PUMP] ON (indicator LED should light) | soil state changed | relay_switches=1
[Sensor] soil=1875 mV, moisture=50.0%, pump=ON, LED=ON, fan=35%
[Air] temperature=31.5 C, humidity=68.0%
```

---

## 👥 Tim Pengembang (Kelompok 11)
- **Prodi:** S1 Informatika — Fakultas Teknik Universitas Bengkulu
- **Mata Kuliah:** Teknologi Internet of Things (IoT)

| Nama | NIM |
|---|---|
| Azka Fathiya | G1A024004 |
| Naifah Amanda Noveni | G1A024017 |
| Atikah Putri Utami | G1A024027 |
| Aulia Afdhal Hafidzah | G1A024029 |


## Backend API, Dashboard, dan Kendali WebSocket

Backend FastAPI tersedia di `backend-api/`. Jalankan server sesuai petunjuk pada [backend-api/README.md](backend-api/README.md), lalu buka dashboard pada `http://localhost:8000/` atau Swagger UI pada `http://localhost:8000/docs`.

Fitur yang disediakan:
- `POST /api/v1/telemetry` menerima data sensor tervalidasi (201 untuk payload valid, 422 untuk payload yang gagal validasi Pydantic).
- `GET /api/v1/stats` melaporkan jumlah telemetri, status pompa, klien WebSocket, dan penolakan Auto-Flood Guard.
- Tombol pompa di dashboard mengirim perintah melalui WebSocket dan menerima `ACK`; event `WS-PUSH` disiarkan ke klien tersambung.
- Auto-Flood Guard membatasi laju ingest per perangkat dan mengembalikan 429 ketika batas dilampaui.

Pengujian aktual melalui Swagger UI dan tangkapan Wireshark perlu dilakukan setelah server dijalankan; instruksi verifikasinya ada di `backend-api/README.md`.

Laporan empat indikator progres tersedia dalam [PDF](docs/laporan-progres-backend-minggu-04.pdf) dan [HTML](docs/laporan-progres-backend-minggu-04.html). Status bukti Wireshark dan push Git dicatat sesuai hasil yang benar-benar tersedia.

## Cara kerja indikator lampu pompa

LED hijau pada rangkaian adalah **indikator pompa**, bukan indikator bahwa tanah sedang basah. Firmware menyalakan pompa dan LED ketika hasil sensor menunjukkan tanah kering di bawah 35%. Di rentang 35–60% histeresis mempertahankan keadaan sebelumnya: jika pompa menyala saat kering, LED tetap menyala sampai pembacaan mencapai 60%, lalu pompa dan LED mati. LED dipasang pada GPIO 27 terpisah dari input relay GPIO 26 agar indikator tetap mengikuti status pompa walaupun modul relay memakai logika aktif-rendah.

Pemetaan standar pada firmware mengasumsikan tegangan sensor lebih tinggi saat kering (2650 mV = 0%) dan lebih rendah saat basah (1100 mV = 100%). Ukur tegangan sensor pada kondisi kering dan basah untuk menyesuaikan `SOIL_DRY_MV` dan `SOIL_WET_MV` di `firmware/src/main.cpp`. Jika tegangan sensor Anda justru naik saat basah, balik nilai kalibrasinya; jangan membalik logika relay sebagai pengganti kalibrasi sensor.

