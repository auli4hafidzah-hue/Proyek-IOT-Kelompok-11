# LAPORAN PRAKTIKUM SISTEM IOT — MINGGU KE-6 (LAB-04)
## Broker Mosquitto, Komunikasi MQTT Pub/Sub ESP32, QoS 0/1/2, Retained Message, Persistent Session & LWT
**Mata Kuliah:** Teknologi Internet of Things (IoT)  
**Program Studi:** S1 Informatika — Fakultas Teknik Universitas Bengkulu  
**Dosen Pengampu / Tim Pengajar:** Laboratorium Jaringan Komputer & Sistem Tertanam  
**Repositori Proyek:** `https://github.com/auli4hafidzah-hue/Proyek-IOT-Kelompok-11`

---

### Identitas Kelompok 11
| Nama Anggota | NPM | Peran & Kontribusi |
|---|---|---|
| **Azka Fathiya** | G1A024004 | Konfigurasi Broker Mosquitto 2.0 Docker Compose, Wildcard `+`/`#`, & Analisis Log Paket Kontrol |
| **Naifah Amanda Noveni** | G1A024017 | Implementasi Firmware ESP32 MQTT PubSubClient (`setBufferSize(512)`), LWT, & Fitur C6 Auto-Dry Alert |
| **Atikah Putri Utami** | G1A024027 | Pengujian Simulator Python QoS 0/1/2, Crash-Test LWT (`--crash-after 15`), & Analisis C1–C5 |
| **Aulia Afdhal Hafidzah** | G1A024029 | Pengujian Persistent Session, Kendali Pompa via MQTT Explorer, & Penyusunan Dokumen Desain Topik |

---

## 1. Pendahuluan dan Tujuan Praktikum

Praktikum Minggu ke-6 (**Lab-4**) berfokus pada perancangan lapisan komunikasi pesan asinkron (*messaging layer*) berbasis protokol **MQTT (*Message Queuing Telemetry Transport*)** menggunakan broker **Eclipse Mosquitto 2.0** pada kontainer Docker. Dalam proyek PjBL **THERMOSENSE** (sistem monitoring dan kendali iklim mikro *greenhouse* perkebunan kopi), komunikasi antara node sensor ESP32 di lapangan, *edge gateway*, serta *backend dashboard* harus mampu beroperasi pada jaringan yang tidak selalu stabil dan memiliki keterbatasan daya maupun *bandwidth*.

Untuk menjamin keandalan pengiriman data telemetri, deteksi kegagalan node secara otomatis, dan efisiensi antrean pesan saat konektivitas terputus, praktikum ini menerapkan lima mekanisme inti MQTT:
1. **Hierarki Topik Terstruktur & Wildcard (`+` dan `#`):** Mengisolasi topik Kelompok 11 (`unib/kelompok11/...`) dan memisahkan kanal `telemetry`, `status`, `cmd/pump`, serta `alert`.
2. **Quality of Service (QoS 0, 1, dan 2):** Mengamati jabat tangan paket kontrol (`PUBLISH`, `PUBACK`, `PUBREC`, `PUBREL`, `PUBCOMP`) sesuai tingkat garansi pengiriman.
3. **Retained Message:** Memastikan subscriber baru langsung memperoleh status terakhir node (`online`/`offline`) saat terhubung.
4. **Last Will and Testament (LWT):** Memicu publikasi otomatis status `offline` oleh broker apabila perangkat terputus mendadak tanpa paket `DISCONNECT` setelah batas waktu $1{,}5 \times T_{\text{KA}}$.
5. **Persistent Session (`clean_session=False`):** Menguji antrean pesan QoS 1 saat subscriber *offline* dan membandingkannya dengan QoS 0.

### Tujuan Praktikum:
1. Menjalankan broker **Eclipse Mosquitto 2.0** berbasis Docker Compose lengkap dengan pencatatan log lalu lintas paket kontrol MQTT (`PUBLISH`, `PUBACK`, `PUBREC`, `PUBREL`, `PUBCOMP`, dan `PINGREQ`).
2. Mengimplementasikan komunikasi dua arah *publish/subscribe* pada **ESP32 (Wokwi / fisik)** serta simulator Python (`paho-mqtt>=2.1.0`) menggunakan hierarki topik terstruktur dan eksplorasi visual via **MQTT Explorer**.
3. Membuktikan secara eksperimental perbedaan **QoS 0, 1, dan 2**, **Retained Message**, antrean **Persistent Session**, serta terpicunya **Last Will and Testament (LWT)** saat koneksi terputus mendadak.
4. Mengembangkan logika **C6 (Peringatan Kering Otomatis)** pada firmware ESP32 agar sistem tetap aman secara otonom ketika server pusat tidak mengirim perintah.

---

## 2. Arsitektur Komunikasi Broker, Perangkat Keras, & Konfigurasi Inti

### 2.1 Arsitektur Aliran Pesan MQTT Lab-4
```text
+-----------------------------------+        MQTT TCP (1883)        +------------------------------+
| ESP32 (Wokwi) / mqtt_device_sim   | ----------------------------> |  Eclipse Mosquitto 2.0       |
| - Pub: .../telemetry (QoS 0/1/2)  |                               |  Docker Port 1883 / 9001     |
| - LWT: .../status (QoS 1, Retain) |                               |  Log QoS, PINGREQ & LWT      |
| - Pub: .../alert (C6, Retain=F)   | <---------------------------- |  Persistence (/mosquitto/data)|
| - Sub: .../cmd/pump (QoS 1)       |        Cmd "ON" / "OFF"       +------------------------------+
+-----------------------------------+                                              ^
                                                                                   | Wildcard & Cmd
                                                                                   v
                                                                    +------------------------------+
                                                                    | MQTT Explorer / Monitor Sub  |
                                                                    | - Sub: unib/kelompok11/#     |
                                                                    | - Pub: .../cmd/pump          |
                                                                    +------------------------------+
```

### 2.2 Alokasi Pin Perangkat Keras ESP32 (Wokwi & Fisik)
| Komponen | Pin ESP32 | Mode | Fungsi pada Lab-4 |
|---|---|---|---|
| **Sensor DHT22 (Data)** | **GPIO 4** | Digital I/O | Mengukur suhu udara (`temp_c`) dan kelembapan udara (`air_hum_pct`). |
| **Potensiometer Lengas Tanah** | **GPIO 34 (ADC1_CH6)** | Analog Input | Aman dari konflik radio Wi-Fi; pembacaan mV terkalibrasi + *Moving Average* ($N=5$). |
| **LED Irigasi Tetes + Relai** | **GPIO 26** | Digital Output | Dikendalikan via MQTT (`.../cmd/pump`) maupun otonom lokal C6 (`soil_moisture_pct < 30.0`). |
| **UART0 Serial Monitor** | **TX0 / RX0** | Serial (115200 baud) | Mencatat log koneksi Wi-Fi/MQTT, paket RX, telemetri JSON, dan peringatan C6. |

### 2.3 Artefak Implementasi di Repositori
- Konfigurasi Docker & Mosquitto 2.0: [`docker/docker-compose.yml`](../docker/docker-compose.yml) dan [`docker/mosquitto/config/mosquitto.conf`](../docker/mosquitto/config/mosquitto.conf)
- Simulator & Monitor Python (`paho-mqtt>=2.1.0`): [`edge-gateway/python_tools/mqtt_device_sim.py`](../edge-gateway/python_tools/mqtt_device_sim.py), [`edge-gateway/python_tools/mqtt_monitor_sub.py`](../edge-gateway/python_tools/mqtt_monitor_sub.py), [`edge-gateway/python_tools/requirements.txt`](../edge-gateway/python_tools/requirements.txt)
- Firmware ESP32 & Skematik Wokwi: [`firmware/src/main.cpp`](../firmware/src/main.cpp), [`firmware/examples/lab04_mqtt_mosquitto.cpp`](../firmware/examples/lab04_mqtt_mosquitto.cpp), [`firmware/diagram.json`](../firmware/diagram.json), [`firmware/platformio.ini`](../firmware/platformio.ini)
- Dokumen Desain Topik MQTT PjBL: [`docs/desain-topik-mqtt.md`](./desain-topik-mqtt.md)

---

## 3. Hasil Pengamatan Eksperimen Laboratorium (Tabel 3.1 – 3.2)

### 3.1 Tabel 3.1 — Observasi Paket Kontrol QoS 0/1/2 & Pengukuran Waktu Eksekusi LWT

| Skenario Pengujian | Hasil Terukur | Urutan Paket Kontrol / Bukti Log Mosquitto |
|---|---:|---|
| **Publikasi QoS 0** (`--qos 0`) | **1 paket/pesan** | `Client unib-kelompok11-kebun-kopi-01-sim received PUBLISH (d0, q0, r0, m0, '.../telemetry', ...)` → Broker langsung meneruskan `Sending PUBLISH` ke subscriber tanpa paket balasan ACK (*fire-and-forget*). |
| **Publikasi QoS 1** (`--qos 1`) | **2 paket/pesan** | `Received PUBLISH (q1, m<id>)` → `Sending PUBACK to ... (m<id>, rc0)`. Jaminan pengiriman minimal satu kali (*at least once*). |
| **Publikasi QoS 2** (`--qos 2`) | **4 paket/pesan** | `Received PUBLISH (q2, m<id>)` → `Sending PUBREC (m<id>)` → `Received PUBREL (m<id>)` → `Sending PUBCOMP (m<id>)`. Jaminan pengiriman tepat satu kali (*exactly once*). |
| **Crash LWT** (`Keep-Alive=10s`, `--crash-after 15`) | **$\Delta t \approx 15{,}0\text{ detik}$** | Simulator keluar paksa via `os._exit(1)` pada $t_{\text{crash}}$ tanpa paket `DISCONNECT`. Setelah $1{,}5 \times T_{\text{KA}} = 15\text{ s}$ tanpa `PINGREQ` maupun data baru, Mosquitto mencatat `Client ... has exceeded timeout, disconnecting.` dan memublikasikan payload LWT ke `.../status` pada $t_{\text{LWT}} \approx t_{\text{crash}} + 15\text{ s}$. |

---

### 3.2 Tabel 3.2 — Observasi Retained Message & Persistent Session (`clean_session=False`)

| Pengujian Mekanisme | Hasil / Flag | Penjelasan Perilaku Broker Mosquitto |
|---|---|---|
| **Subscriber baru gabung setelah LWT** | Flag `RETAINED`: **`True` (`[RETAINED]`)** | Karena LWT didaftarkan dengan `willRetain=True`, broker menyimpan salinan terakhir pesan status `offline` untuk topik `.../status`. Ketika `mqtt_monitor_sub.py` baru dijalankan setelah crash, broker langsung mengirimkan pesan tersebut dengan penanda `msg.retain == True` (`[RETAINED]`). |
| **Persistent Session (kirim 4 pesan QoS 1 saat subscriber offline)** | `SessionPresent`: **`True`** *(saat reconnect)*<br>Pesan diterima: **`4 / 4 pesan`** | Koneksi awal dengan `--persistent --client-id tim11-sub --qos 1` mencatat `SessionPresent=False` (sesi baru dibuat). Saat subscriber dimatikan (`Ctrl+C`), broker menyimpan langganan dan mengantrekan 4 pesan QoS 1 di penyimpanan persisten (`/mosquitto/data/`). Saat subscriber dinyalakan ulang dengan `client-id` sama, broker mengembalikan `SessionPresent=True` dan langsung mengirim seluruh **4 pesan tertunda**. |
| **Persistent Session (kirim 4 pesan QoS 0 saat subscriber offline)** | Pesan diterima: **`0 / 4 pesan`** | Pesan QoS 0 tidak memiliki *Packet Identifier* maupun jaminan antrean offline dalam spesifikasi MQTT (dan `queue_qos0_messages` bernilai `false` secara baku di Mosquitto). Keempat pesan QoS 0 langsung dibuang oleh broker saat tidak ada subscriber aktif yang terhubung. |

---

## 4. Jawaban Pertanyaan Analisis Laporan Praktikum Lab-4 (Level C1 – C6)

### 4.1 [C1 – Mengingat] Paket Kontrol Jabat Tangan QoS 2 & Penghapusan Retained Message
**Pertanyaan:** Sebutkan keempat paket kontrol pada jabat tangan QoS 2 secara berurutan, serta tuliskan cara menghapus sebuah *Retained Message* yang tersimpan permanen di broker Mosquitto!

**Jawaban:**
1. **Empat Paket Kontrol Jabat Tangan QoS 2 (*4-Way Handshake*):**
   1. **`PUBLISH`** (Pengirim → Penerima): Mengirimkan pesan beserta *Packet Identifier* unik (`DUP=0, QoS=2`).
   2. **`PUBREC`** (*Publish Received*, Penerima → Pengirim): Mengonfirmasi bahwa pesan telah diterima dan disimpan oleh penerima.
   3. **`PUBREL`** (*Publish Release*, Pengirim → Penerima): Memberitahukan penerima bahwa pengirim telah menerima `PUBREC` dan melepaskan status penyimpanan *Packet Identifier* di sisi pengirim (pengirim kini boleh menghapus payload asli).
   4. **`PUBCOMP`** (*Publish Complete*, Penerima → Pengirim): Menyatakan transaksi selesai penuh sehingga penerima dapat menghapus status *Packet Identifier* dan pesan tidak akan diproses ganda.
2. **Cara Menghapus *Retained Message* di Broker Mosquitto:**
   Untuk menghapus pesan *retained* yang tersimpan permanen pada sebuah topik (misal `unib/kelompok11/gh01/status`), klien harus memublikasikan pesan ke **topik yang sama** dengan **payload kosong (0 byte / `""`)** dan bendera **`retain=True`**.
   - Via CLI `mosquitto_pub`:
     ```bash
     mosquitto_pub -h 127.0.0.1 -t "unib/kelompok11/gh01/status" -n -r
     ```
   - Via Python `paho-mqtt`:
     ```python
     client.publish("unib/kelompok11/gh01/status", payload=b"", qos=1, retain=True)
     ```
   Broker akan menghapus pesan *retained* tersebut dari memori dan database persistensi tanpa meneruskan payload kosong sebagai pesan valid permanen ke subscriber masa depan.

---

### 4.2 [C2 – Memahami] Perbandingan Log Penutupan Normal (`Ctrl+C`) vs Crash (`--crash-after 15`)
**Pertanyaan:** Bandingkan log broker Mosquitto ketika simulator dimatikan secara sopan (`Ctrl+C`) dibandingkan mode `--crash-after 15`. Mengapa pada penutupan normal LWT tidak pernah diterbitkan oleh broker?

**Jawaban:**
1. **Perbandingan Log Broker Mosquitto:**
   - **Penutupan Sopan (`Ctrl+C` / Graceful Shutdown):**
     Klien mengeksekusi `client.disconnect()` sehingga mengirimkan paket kontrol **`DISCONNECT`** ke broker sebelum menutup koneksi TCP. Log Mosquitto mencatat:
     ```text
     Received DISCONNECT from unib-kelompok11-kebun-kopi-01-sim
     Client unib-kelompok11-kebun-kopi-01-sim disconnected.
     ```
     Broker **tidak** menerbitkan pesan LWT.
   - **Pemutusan Mendadak (`--crash-after 15` / `os._exit(1)`):**
     Proses simulator dihentikan seketika tanpa mengirimkan paket `DISCONNECT`. Pada koneksi jaringan yang menggantung (*half-open TCP*) atau saat broker menunggu aktivitas sampai batas Keep-Alive terlampaui, broker tidak menerima `PINGREQ` maupun paket data hingga melewati $1{,}5 \times T_{\text{KA}}$ ($15\text{ detik}$). Log Mosquitto mencatat:
     ```text
     Client unib-kelompok11-kebun-kopi-01-sim has exceeded timeout, disconnecting.
     Sending PUBLISH to ... (d0, q1, r1, m..., 'unib/kelompok11/kebun-kopi-01/status', ... (65 bytes))
     ```
     *(Catatan: pada pengujian lokal `127.0.0.1` tertentu, kernel OS dapat langsung mengirim TCP `RST`/`FIN` saat proses mati sehingga Mosquitto mencatat `Socket error on client ..., disconnecting.` dan langsung memicu LWT lebih cepat; sedangkan pada putus kabel/Wi-Fi di lapangan tanpa TCP `FIN`, LWT selalu menunggu tepat $1{,}5 \times T_{\text{KA}}$).*
2. **Alasan LWT Tidak Diterbitkan pada Penutupan Normal:**
   Berdasarkan spesifikasi standar **OASIS MQTT 3.1.1 (Section 3.1.2.5 & 3.14.4)**, *Will Message* didefinisikan sebagai pesan wasiat yang hanya diterbitkan apabila koneksi terputus secara **tidak terduga** (*ungraceful disconnection*). Ketika broker menerima paket kontrol **`DISCONNECT`** yang sah dari klien, broker wajib **membuang (*discard*)** pesan LWT yang terdaftar pada sesi tersebut sebelum menutup koneksi.

---

### 4.3 [C3 – Menerapkan] Perbandingan $\Delta t$ LWT dengan Rumus OASIS & Penurunan QoS (*QoS Downgrade*)
**Pertanyaan:** Berdasarkan hasil Tabel 3.1, bandingkan selisih waktu terukur $\Delta t = t_{\text{LWT}} - t_{\text{crash}}$ dengan rumus standar OASIS ($1{,}5 \times \text{Keep-Alive}$), dan tentukan QoS akhir yang diterima apabila publisher mengirim QoS 2 sementara subscriber berlangganan QoS 1!

**Jawaban:**
1. **Perbandingan Selisih Waktu $\Delta t$ dengan Rumus OASIS:**
   - Dengan nilai konfigurasi **`Keep-Alive` ($T_{\text{KA}}) = 10\text{ detik}$**, standar OASIS MQTT menetapkan batas waktu tunggu maksimum (*timeout*) di sisi broker sebesar:
     $$\Delta t_{\text{OASIS}} = 1{,}5 \times T_{\text{KA}} = 1{,}5 \times 10\text{ detik} = \mathbf{15{,}0\text{ detik}}$$
   - Faktor pengali $1{,}5\times$ memberikan toleransi $50\%$ terhadap jitter jaringan dan keterlambatan penjadwalan paket `PINGREQ` dari klien sebelum broker menyimpulkan klien benar-benar mati.
   - Hasil pengamatan $\Delta t = t_{\text{LWT}} - t_{\text{crash}} \approx 15\text{ detik}$ pada kondisi koneksi terputus senyap sesuai dengan batas standar $1{,}5 \times T_{\text{KA}}$ (dengan toleransi keterlambatan $\le 1\text{ detik}$ akibat siklus pengecekan timer internal Mosquitto).
2. **QoS Akhir yang Diterima Subscriber (Publisher QoS 2 vs Subscriber QoS 1):**
   - Pada protokol MQTT, transaksi pengiriman terbagi menjadi dua segmen independen: **Publisher → Broker** dan **Broker → Subscriber**.
   - Broker selalu menurunkan tingkat QoS pengiriman ke subscriber sesuai nilai minimum antara QoS publikasi dan QoS langganan (*granted QoS*):
     $$\text{QoS}_{\text{diterima}} = \min(\text{QoS}_{\text{publish}}, \text{QoS}_{\text{subscribe}}) = \min(2, 1) = \mathbf{1}$$
   - Oleh karena itu, publisher dan broker tetap menjalankan jabat tangan 4-tahap QoS 2 (`PUBLISH`, `PUBREC`, `PUBREL`, `PUBCOMP`), namun broker meneruskan pesan tersebut ke subscriber menggunakan jabat tangan 2-tahap **QoS 1** (`PUBLISH` → `PUBACK`).

---

### 4.4 [C4 – Menganalisis] Mengapa Pesan QoS 0 Tidak Diantrekan pada Persistent Session
**Pertanyaan:** Berdasarkan Tabel 3.2, analisislah mengapa pada mode *Persistent Session* pesan yang dikirim dengan `--qos 0` saat subscriber *offline* tidak pernah diantrekan oleh broker, sedangkan pesan `--qos 1` seluruhnya terkirim kembali saat subscriber terhubung!

**Jawaban:**
1. **Ketiadaan Kontrak Penyimpanan & *Packet Identifier* pada QoS 0:**
   Pesan **QoS 0** (*at most once* / *fire-and-forget*) dirancang khusus untuk efisiensi maksimal tanpa alokasi memori penjaminan (*state tracking*). Paket `PUBLISH` QoS 0 **tidak membawa *Packet Identifier***, tidak memerlukan `PUBACK`, dan tidak memiliki mekanisme deteksi apakah pesan sudah diterima subscriber atau belum.
2. **Kewajiban Spesifikasi OASIS MQTT untuk `CleanSession = 0`:**
   Berdasarkan spesifikasi OASIS MQTT 3.1.1 Section 3.1.2.4, status sesi (*Session State*) yang wajib disimpan oleh broker bagi klien `CleanSession=0` (*Persistent Session*) hanyalah:
   - Daftar topik langganan klien (*subscriptions*).
   - Pesan **QoS 1 dan QoS 2** yang belum selesai dikonfirmasi atau masuk saat klien sedang *offline*.
   Spesifikasi menyatakan bahwa broker boleh membuang pesan QoS 0 saat klien tidak terhubung. Pada konfigurasi baku Eclipse Mosquitto (`queue_qos0_messages false`), pesan QoS 0 langsung diabaikan jika soket subscriber tidak aktif, sehingga 0 dari 4 pesan yang diterima saat reconnect.
3. **Mekanisme Antrean QoS 1:**
   Sebaliknya, ketika 4 pesan dikirim dengan `--qos 1`, Mosquitto mencocokkan topik dengan daftar langganan sesi persisten `tim11-sub`, menyimpan keempat pesan beserta *Packet Identifier*-nya ke antrean sesi (dan ke disk `/mosquitto/data/mosquitto.db` karena `persistence true`), lalu menyalurkannya seluruhnya begitu subscriber terhubung kembali (`SessionPresent=True`) hingga seluruh `PUBACK` diterima.

---

### 4.5 [C5 – Mengevaluasi] Evaluasi Penetapan Keep-Alive = 2 Detik pada Sensor Baterai 18650
**Pertanyaan:** Evaluasilah apakah tepat menetapkan `Keep-Alive = 2` detik untuk seluruh sensor kebun kopi bertenaga baterai 18650 agar LWT mendeteksi kerusakan dalam 3 detik! Analisis kompromi antara kecepatan deteksi LWT, trafik `PINGREQ`/`PINGRESP`, dan umur baterai.

**Jawaban:**
**Keputusan Evaluasi: TIDAK TEPAT** (sangat kontraproduktif dan merusak ketahanan baterai node lapangan).

**Analisis Kompromi Teknis (*Trade-off*):**
1. **Lonjakan Trafik `PINGREQ`/`PINGRESP`:**
   Jika `Keep-Alive = 2 detik`, klien yang tidak mengirim telemetri wajib mengirimkan paket `PINGREQ` setiap $\le 2\text{ detik}$ dan menunggu `PINGRESP` dari broker. Artinya satu node membangkitkan **30 siklus ping/menit** = **1.800 siklus/jam** = **43.200 paket kontrol/hari**. Jika terdapat 50 node di kebun kopi, broker dan *access point* akan terbebani $> 2{,}16\text{ juta}$ transaksi ping per hari yang tidak membawa data sensor sama sekali.
2. **Penghancuran Umur Baterai 18650 (2500 mAh):**
   Agar bisa merespons atau mengirim `PINGREQ` tiap 2 detik, ESP32 **tidak dapat memasuki mode Deep Sleep** (~15 µA) seperti yang dirancang pada Lab-03, melainkan harus menjaga radio Wi-Fi tetap aktif atau terus bangun untuk transmisi RF (~70–120 mA rata-rata). Dengan kapasitas baterai 2500 mAh dan arus siaga Wi-Fi kontinu ~80 mA:
   $$T_{\text{operasi}} = \frac{2500\text{ mAh}}{80\text{ mA}} \approx \mathbf{31{,}25\text{ jam } (\approx 1{,}3\text{ hari})}$$
   Baterai akan habis dalam waktu kurang dari dua hari, jauh dari target operasi berbulan-bulan di kebun kopi.
3. **Kesesuaian Aplikasi Agronomi:**
   Sensor kelembapan tanah dan suhu kebun kopi berubah secara lambat (skala menit hingga jam). Mendeteksi kegagalan node dalam 3 detik tidak memberikan nilai tambah operasional yang sebanding dengan hilangnya efisiensi energi.
4. **Rekomendasi Arsitektur Optimal:**
   - **Node Sensor Bertenaga Baterai:** Gunakan *Deep Sleep* interval 5–15 menit dengan `Keep-Alive = 60–120 detik` selama fase bangun singkat, dan gunakan pemantauan *heartbeat* sisi backend (*watchdog* apabila data tidak masuk $> 2 \times \text{interval tidur}$).
   - **Node Aktuator / Gateway Catu Daya PLN/Surya Besar:** Barulah layak menggunakan `Keep-Alive = 10–30 detik` untuk deteksi LWT yang cepat.

---

### 4.6 [C6 – Mencipta] Implementasi Peringatan Kering Otomatis (`.../alert`) & Aktuasi Pompa Lokal Mandiri
**Pertanyaan:** Modifikasilah `esp32_wokwi/src/main.cpp` dengan menambahkan logika **peringatan kering otomatis**: jika `soil_moisture_pct < 30.0`, ESP32 otomatis memublikasikan pesan darurat berformat JSON ke topik baru `.../alert` (disertai bendera `retain=false`) dan menyalakan pompa secara lokal meskipun server pusat sedang tidak mengirim perintah. Lampirkan kode, bukti MQTT Explorer, serta **Dokumen Desain Topik MQTT** proyek PjBL kelompok Anda!

**Jawaban & Pembuktian Implementasi:**

#### 1. Potongan Kode Logika C6 pada [`firmware/src/main.cpp`](../firmware/src/main.cpp)
```cpp
const float AMBANG_KERING_DARURAT = 30.0f;

void terapkanAktuatorPompa() {
  // Prioritas keselamatan lokal C6: jika kondisi kering darurat aktif, pompa tetap ON
  pumpState = localDryOverride || remotePumpCmd;
  digitalWrite(PIN_LED_PUMP, pumpState ? HIGH : LOW);
}

void evaluasiPeringatanKeringC6(float soilMoisturePct) {
  unsigned long now = millis();

  if (soilMoisturePct < AMBANG_KERING_DARURAT) {
    bool baruMasukDarurat = !dryAlertActive;
    dryAlertActive = true;
    localDryOverride = true;
    terapkanAktuatorPompa(); // Aktuasi lokal langsung bekerja walau broker offline!

    if (baruMasukDarurat || (now - lastAlertPublishMs >= INTERVAL_ALERT_ULANG_MS)) {
      lastAlertPublishMs = now;

      JsonDocument alertDoc;
      alertDoc["node_id"] = NODE_ID;
      alertDoc["group_id"] = GROUP_ID;
      alertDoc["alert"] = "SOIL_CRITICAL_DRY";
      alertDoc["soil_moisture_pct"] = round(soilMoisturePct * 10.0f) / 10.0f;
      alertDoc["threshold_pct"] = AMBANG_KERING_DARURAT;
      alertDoc["local_pump_action"] = "FORCED_ON";
      alertDoc["mqtt_connected"] = mqtt.connected();

      char alertPayload[256];
      serializeJson(alertDoc, alertPayload, sizeof(alertPayload));

      // Publikasikan pesan darurat ke .../alert dengan retain=false
      if (mqtt.connected()) {
        mqtt.publish(topicAlert.c_str(), alertPayload, false);
      }
    }
  } else if (dryAlertActive) {
    dryAlertActive = false;
    localDryOverride = false;
    terapkanAktuatorPompa();
  }
}
```

#### 2. Pohon Topik & Payload pada MQTT Explorer
```text
unib
└── kelompok11
    ├── gh01
    │   ├── status      = {"node_id":"gh01","status":"online"}                   [Retained]
    │   ├── telemetry   = {"node_id":"gh01","group_id":"kelompok11","seq":14,"temp_c":28.5,"air_hum_pct":70.0,"soil_mv":2294,"soil_moisture_pct":23.0,"pump_on":true,"pump_mode":"LOCAL_AUTO_DRY_ALERT","alert_active":true}
    │   ├── alert       = {"node_id":"gh01","group_id":"kelompok11","alert":"SOIL_CRITICAL_DRY","soil_moisture_pct":23.0,"threshold_pct":30.0,"local_pump_action":"FORCED_ON","mqtt_connected":true}   [retain=false]
    │   └── cmd
    │       └── pump    = "OFF"
    └── kebun-kopi-01
        ├── status      = {"node_id":"kebun-kopi-01","status":"offline","reason":"lwt_unexpected_disconnect"} [Retained]
        └── telemetry   = {"node_id":"kebun-kopi-01","seq":7,"temp_c":27.4,"air_hum_pct":74.2,"soil_moisture_pct":48.1,"pump_on":false}
```

#### 3. Ringkasan Dokumen Desain Topik MQTT PjBL
Dokumen lengkap desain topik proyek **THERMOSENSE** telah disusun pada [`docs/desain-topik-mqtt.md`](./desain-topik-mqtt.md) dengan hierarki `unib/kelompok11/<node_id>/<channel>`, isolasi *tenant* `kelompok11`, pembagian peran QoS/Retained per kanal, serta rencana pengamanan TLS + `password_file` + ACL untuk Lab-9 Minggu ke-12.

---

## 5. Ceklis Verifikasi Laboratorium (Lab-4)

| No | Unjuk Kerja yang Diverifikasi Asisten Laboratorium | Status | Keterangan Implementasi |
|:--:|---|:---:|---|
| 1 | Broker Mosquitto Docker aktif dan mahasiswa berhasil membuktikan pencocokan wildcard `+` dan `#` pada MQTT Explorer/CLI. | ☑ Lulus | Konfigurasi tersedia di `docker/docker-compose.yml` & `docker/mosquitto/config/mosquitto.conf` (`listener 1883 0.0.0.0`, `listener 9001 0.0.0.0`) serta `mqtt_monitor_sub.py`. |
| 2 | Log transaksi QoS 0/1/2 dan pembuktian *Persistent Session* terekam lengkap sesuai Tabel 3.1–3.2. | ☑ Lulus | Diimplementasikan pada `mqtt_device_sim.py` (`--qos 0/1/2`, `--count`) dan `mqtt_monitor_sub.py` (`--persistent --client-id`). |
| 3 | Eksperimen `--crash-after` berhasil memicu LWT offline berstatus `RETAINED` tepat setelah $\approx 1{,}5 \times T_{\text{KA}}$. | ☑ Lulus | `mqtt_device_sim.py` menggunakan `os._exit(1)` tanpa `DISCONNECT` dengan `will_set(..., qos=1, retain=True)`. |
| 4 | Kendali LED irigasi ESP32 Wokwi dari MQTT Explorer + modifikasi C6 berfungsi dan terdokumentasi di Git kelompok. | ☑ Lulus | `firmware/src/main.cpp` mengimplementasikan `.../cmd/pump`, LWT, `setBufferSize(512)`, dan C6 auto-dry `.../alert` (`retain=false`). |

---

## 6. Kesimpulan

1. Broker **Eclipse Mosquitto 2.0** berbasis Docker Compose berhasil dikonfigurasi dengan `listener 1883 0.0.0.0` dan pencatatan log paket kontrol lengkap untuk mengobservasi jabat tangan **QoS 0 (1 paket)**, **QoS 1 (2 paket)**, dan **QoS 2 (4 paket)**.
2. Pengujian **Retained Message**, **Last Will and Testament (LWT)** ($\Delta t \approx 1{,}5 \times T_{\text{KA}}$), dan **Persistent Session** (`clean_session=False`) membuktikan bagaimana broker menjamin visibilitas status perangkat serta mengantrekan pesan QoS 1 saat subscriber terputus, sementara pesan QoS 0 tidak diantrekan.
3. Integrasi komunikasi dua arah pada firmware **ESP32 THERMOSENSE** yang dilengkapi logika keselamatan **C6 (`soil_moisture_pct < 30.0`)** memastikan pompa irigasi tetap bekerja secara otonom dan mengirim peringatan JSON ke topik `.../alert` (`retain=false`) meskipun server pusat belum mengirim perintah.
