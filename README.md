# 🌡️ THERMOSENSE — Proyek IoT Kelompok 11
### Sistem Monitoring & Kendali Mikro-Iklim Greenhouse Berbasis ESP32 & MQTT

**Praktikum IoT: Laboratorium Jaringan Komputer & Sistem Tertanam — S1 Informatika FT UNIB**  
- **Minggu 1 (Lab-0):** Toolchain PlatformIO, Simulator Wokwi, Git, & Telemetri Suhu DHT22
- **Minggu 2 (Lab-1):** GPIO Digital/Analog, ADC1 Terkalibrasi, Filter Moving Average, Kendali Histeresis Relai Pompa, Modulasi PWM Kipas LEDC, & Proteksi Dry-Run C6
- **Minggu 3 (Lab-03):** Bus Bersama I2C (`0x76` BMP280 & `0x3C` OLED SSD1306), Manajemen Daya Deep Sleep, & Persistensi RTC Slow Memory (`RTC_DATA_ATTR`)
- **Minggu 6 (Lab-4):** Broker Eclipse Mosquitto 2.0 (Docker Compose), ESP32 MQTT Pub/Sub (`PubSubClient`), QoS 0/1/2, Retained Message, Persistent Session, LWT, & C6 Auto-Dry Alert

---

## 📋 Deskripsi Progress Minggu Ke-6 (Lab-4)
Pada Minggu ke-6, sistem **THERMOSENSE** ditingkatkan dengan lapisan komunikasi pesan asinkron **MQTT** berbasis **Eclipse Mosquitto 2.0**:
1. **Broker Mosquitto 2.0 (Docker Compose):** Berjalan di port `1883` (TCP) dan `9001` (WebSocket) dengan persistensi sesi (`/mosquitto/data/`) serta pencatatan log paket kontrol (`PUBLISH`, `PUBACK`, `PUBREC`, `PUBREL`, `PUBCOMP`, `PINGREQ`).
2. **Firmware ESP32 MQTT Dua Arah (`firmware/src/main.cpp`):**
   - Terisolasi pada namespace kelompok: `unib/kelompok11/gh01/...`
   - Menggunakan `mqtt.setBufferSize(512)` serta koneksi non-blocking lengkap dengan registrasi **LWT** (`willQoS=1`, `willRetain=true`) dan status `online` *retained*.
   - **Subscribe (`.../cmd/pump`):** Mengendalikan aktuator LED/relai irigasi tetes pada **GPIO 26** dari MQTT Explorer (`"ON"` / `"OFF"`).
   - **Fitur C6 Auto-Dry Alert (`.../alert`):** Apabila `soil_moisture_pct < 30.0`, ESP32 langsung menyalakan pompa secara otonom lokal (walau server pusat tidak mengirim perintah) dan mengirim JSON darurat ke `unib/kelompok11/gh01/alert` (`retain=false`).
3. **Simulator & Monitor Python (`edge-gateway/python_tools/`):**
   - `mqtt_monitor_sub.py`: Mendukung wildcard `+`/`#`, inspeksi flag `[RETAINED]`, dan uji *Persistent Session* (`--persistent --client-id`).
   - `mqtt_device_sim.py`: Mendukung uji jabat tangan QoS `0/1/2`, jumlah pesan (`--count`), dan simulasi crash mendadak pemicu LWT (`--crash-after 15` via `os._exit(1)`).

---

## 🔧 Antarmuka Perangkat Keras (Pinout Lab-4)

| Komponen Perangkat Keras | Pin ESP32 DevKit V1 | Mode / Fungsi | Keterangan Teknis & Keamanan |
|---|---|---|---|
| **Sensor DHT22** (Data) | **GPIO 4** | Digital I/O | Pembacaan suhu (`temp_c`) dan kelembapan udara (`air_hum_pct`) |
| **Potensiometer Lengas Tanah** | **GPIO 34** | Analog Input (ADC1_CH6) | Aman saat Wi-Fi aktif, `analogReadMilliVolts()` + Moving Average $N=5$ |
| **LED Irigasi Tetes + Relai** | **GPIO 26** | Digital Output | Dikendalikan via MQTT `.../cmd/pump` dan otonom lokal C6 (`< 30.0%`) |
| **UART0 Serial Monitor** | **TX0 / RX0** | Serial Bus (115200 baud) | Log Wi-Fi, MQTT, telemetri JSON, dan status C6 |

---

## 📁 Struktur Direktori Proyek

```
THERMOSENSE/
├── docker/
│   ├── docker-compose.yml              # Kontainer Eclipse Mosquitto 2.0 (1883/9001)
│   └── mosquitto/
│       ├── config/mosquitto.conf       # Konfigurasi listener 0.0.0.0, persistence & log
│       ├── data/                       # Volume persistensi sesi & retained message
│       └── log/                        # Volume log broker
├── edge-gateway/
│   └── python_tools/
│       ├── requirements.txt            # Dependensi paho-mqtt>=2.1.0
│       ├── mqtt_monitor_sub.py         # Subscriber wildcard, retained, & persistent session
│       └── mqtt_device_sim.py          # Simulator QoS 0/1/2 & crash-test LWT
├── firmware/
│   ├── examples/                       # Arsip kode Lab-01 s.d. Lab-04
│   ├── src/main.cpp                    # Firmware aktif Lab-4 (MQTT + LWT + C6 Auto-Dry Alert)
│   ├── diagram.json                    # Skematik rangkaian Wokwi Lab-4
│   └── platformio.ini                  # Konfigurasi PlatformIO + PubSubClient
├── docs/
│   ├── desain-topik-mqtt.md            # Dokumen Desain Topik MQTT PjBL Kelompok 11
│   ├── laporan-lab01-minggu-02.md      # Laporan Lengkap Lab-1 (C1-C6)
│   ├── laporan-lab03-minggu-03.md      # Laporan Lengkap Lab-03 (C1-C6)
│   ├── laporan-lab04-minggu-06.md      # Laporan Lengkap Lab-4 (Tabel 3.1-3.2 & C1-C6)
│   ├── laporan-lab04-minggu-06.html    # Versi HTML Laporan Lab-4
│   └── laporan_proggres_minggu_6.html  # Versi HTML Laporan Progress Minggu ke-6 (siap cetak PDF)
├── Laporan Proggres IOT Praktikum MINGGU KE 1.pdf
├── Laporan Proggres IOT Praktikum MINGGU KE 2.pdf
├── Laporan Proggres IOT Praktikum MINGGU KE 3.pdf
├── Laporan Proggres IOT Praktikum MINGGU KE 6.pdf
└── README.md
```

---

## 🚀 Panduan Menjalankan Eksperimen Lab-4 (Minggu Ke-6)

### 1. Menjalankan Broker Mosquitto (Docker)
```bash
cd docker
docker compose up
```

### 2. Menjalankan Monitor & Simulator Python
```bash
pip install -r edge-gateway/python_tools/requirements.txt

# Terminal 2: Monitor wildcard
python3 edge-gateway/python_tools/mqtt_monitor_sub.py --topic "unib/kelompok11/#" --qos 2

# Terminal 3: Simulator QoS 0/1/2 & LWT crash-test
python3 edge-gateway/python_tools/mqtt_device_sim.py --qos 1 --keepalive 10 --crash-after 15
```

### 3. Build & Simulasi ESP32 di Wokwi
1. Jalankan `pio run` di VS Code PlatformIO untuk menghasilkan `.pio/build/esp32doit-devkit-v1/firmware.bin`.
2. Buka `firmware/diagram.json` dan klik **Start Simulation** pada Wokwi.
3. Hubungkan **MQTT Explorer** ke `broker.hivemq.com:1883` (atau broker lokal via Wokwi Gateway) dan subscribe ke `unib/kelompok11/#`.
4. Kirim payload `"ON"` / `"OFF"` ke `unib/kelompok11/gh01/cmd/pump`, atau putar potensiometer hingga `soil_moisture_pct < 30.0` untuk menguji peringatan darurat C6 pada `unib/kelompok11/gh01/alert`.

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
