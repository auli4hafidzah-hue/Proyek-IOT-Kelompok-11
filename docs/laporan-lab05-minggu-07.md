# LAPORAN PRAKTIKUM SISTEM IOT — MINGGU KE-7 (LAB-05)
## Arsitektur CoAP Multi-Kontainer, Resource Discovery (`/.well-known/core`), Observe (RFC 7641), Emulasi Jaringan `tc netem`, & Analisis P50/P95 RTT
**Mata Kuliah:** Teknologi Internet of Things (IoT)  
**Program Studi:** S1 Informatika — Fakultas Teknik Universitas Bengkulu  
**Dosen Pengampu / Tim Pengajar:** Laboratorium Jaringan Komputer & Sistem Tertanam  

---

### Identitas Kelompok 11
| Nama Anggota | NPM | Peran & Kontribusi |
|---|---|---|
| **Azka Fathiya** | G1A024004 | Pengujian Discovery `/.well-known/core`, `PUT /actuator/siren`, & Resource C6 `/sensor/battery` |
| **Naifah Amanda Noveni** | G1A024017 | Arsitektur CoAP RFC 7252 / RFC 7641 & Integrasi 4 Kontainer Docker |
| **Atikah Putri Utami** | G1A024027 | Pengolahan Statistik P50/P95 RTT, Delivery Ratio, & Pembuatan Grafik C3 |
| **Aulia Afdhal Hafidzah** | G1A024029 | Skrip Emulasi `tc netem` (Skenario A, B, C), Ekspor CSV, & Reset Qdisc |

---

## 1. Arsitektur 4 Kontainer Lab-5 (`docker/lab05/`)

Seluruh layanan Lab-5 diorkestrasi dalam jaringan bridge `lab5-net` melalui [`docker/lab05/docker-compose.yml`](../docker/lab05/docker-compose.yml):

| Kontainer | Port / Protokol | Fungsi Utama |
|---|---|---|
| `lab5-coap-server` | `5683/udp` | Server CoAP menyediakan `/.well-known/core`, `/sensor/temp`, `/sensor/humidity`, `/sensor/battery` (C6), dan `/actuator/siren`. |
| `lab5-coap-observer` | UDP Client | Melakukan discovery, berlangganan **Observe** (`/sensor/temp`, `/sensor/siren`), dan memicu `PUT /actuator/siren` otomatis saat suhu tinggi. |
| `lab5-coap-bridge` | `5050/tcp` | Bridge CoAP-to-HTTP & Web Monitor untuk inspeksi status kontainer, uji discovery/siren, dan stream Observe. |
| `lab5-coap-tester` | `NET_ADMIN` | Runner uji otomatis CoAP, skrip eksperimen `tc netem` (`run_tc_netem_lab5.sh`), dan generator grafik C3 (`analyze_lab5_c3.py`). |

---

## 2. Pengujian Protokol CoAP & Resource Baru C6 (`/sensor/battery`)

1. **Resource Discovery (`GET /.well-known/core`):**  
   Mengembalikan kode `2.05 Content` dengan *Content-Format* `40` (`application/link-format`):
   ```text
   </sensor/temp>;rt="temperature-c";if="sensor";obs,</sensor/humidity>;rt="humidity-pct";if="sensor";obs,</sensor/battery>;rt="battery-pct";if="sensor";obs,</actuator/siren>;rt="siren";if="actuator";obs
   ```
2. **Kendali Aktuator (`PUT /actuator/siren`):**  
   Mengubah status sirine (`ON` / `OFF`) dengan respons `2.04 Changed` serta mendorong notifikasi Observe ke observer aktif.
3. **CoAP Observe (RFC 7641):**  
   Registrasi dengan opsi `Observe: 0` pada `/sensor/temp` dan `/sensor/battery` menghasilkan notifikasi berkala dengan nomor urut `Observe` yang bertambah, kemudian dibatalkan secara bersih dengan `Observe: 1`.
4. **Resource Baru C6 (`GET /sensor/battery`):**  
   Terdaftar di `/.well-known/core` dan mengembalikan status daya node:
   ```json
   {"device_id":"thermosense-coap-01","battery_pct":98.5,"voltage_v":4.18,"low_battery":false,"unit":"%","seq":0}
   ```

---

## 3. Eksperimen `tc netem` (Skenario A, B, C) & Analisis Statistik C3

Skrip [`run_tc_netem_lab5.sh`](../docker/lab05/run_tc_netem_lab5.sh) menjalankan tiga skenario pada interface `eth0`, menyimpan metrik ke CSV, dan memastikan aturan `tc` di-reset dengan `trap cleanup_tc EXIT` (`tc qdisc del dev eth0 root`):
- **Skenario A (`A_Normal`):** Delay `0 ms`, Loss `0%` (Baseline).
- **Skenario B (`B_Delay_150ms`):** `tc qdisc replace dev eth0 root netem delay 150ms 30ms distribution normal`.
- **Skenario C (`C_Loss_20pct`):** `tc qdisc replace dev eth0 root netem delay 100ms 20ms loss 20%`.

### Interpretasi Statistik (P50/P95 RTT & Delivery Ratio):
1. **Penggunaan P50 & P95 vs Mean:** Pada jaringan ber-jitter dan mengalami *packet loss*, distribusi RTT miring ke kanan (*right-skewed*) akibat lonjakan retransmisi (*exponential backoff*). **P50 (Median)** menggambarkan performa tipikal yang tahan terhadap *outlier*, sedangkan **P95** merepresentasikan batas *tail latency* (95% paket selesai di bawah nilai ini).
2. **Perbandingan Protokol:**
   - Pada kondisi **Normal** (terukur lokal: `CoAP_CON` P50 `0.09 ms` / P95 `0.43 ms`, `CoAP_NON` P50 `0.18 ms` / P95 `0.39 ms`, `HTTP_TCP` P50 `3.45 ms` / P95 `36.03 ms`, seluruhnya 100% delivery), CoAP unggul jauh dibanding HTTP/TCP karena bebas overhead *TCP 3-way handshake* dan memakai header biner 4-byte.
   - Pada **Skenario B (Delay/Jitter)**, CoAP cukup menempuh ~1 RTT UDP (~150 ms), sementara HTTP/TCP memerlukan ≥2 RTT (~300+ ms).
   - Pada **Skenario C (Packet Loss 20%)**, `CoAP_NON` mengalami penurunan *Delivery Ratio* sebanding persentase loss (~80%) karena tanpa ACK, sedangkan `CoAP_CON` mempertahankan keandalan tinggi (~98–100%) via retransmisi dengan konsekuensi kenaikan pada **P95 RTT**.

---

## 4. Ceklis Kelulusan Lab-5 (Minggu ke-7)
| No. | Indikator Penilaian Lab-5 | Status |
|:---:|---|:---:|
| 1 | Empat kontainer Lab-5 disiapkan & uji `/.well-known/core`, `PUT /actuator/siren`, dan `Observe` berjalan tanpa galat. | **LULUS** |
| 2 | Eksperimen `tc netem` (Skenario A, B, C), ekspor CSV, dan mekanisme reset `tc` tersedia & teruji. | **LULUS** |
| 3 | Grafik P50/P95 RTT & Delivery Ratio (C3) tersaji lengkap beserta interpretasi statistik yang valid. | **LULUS** |
| 4 | Resource baru C6 (`/sensor/battery`) terdaftar di `/.well-known/core` dan kode + laporan di-push ke Git kelompok. | **LULUS** |
