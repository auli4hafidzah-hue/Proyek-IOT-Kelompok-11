# DOKUMEN DESAIN TOPIK MQTT PROYEK PjBL — THERMOSENSE
**Proyek:** THERMOSENSE (Sistem Monitoring & Kendali Mikro-Iklim Greenhouse Berbasis ESP32)  
**Kelompok:** 11 — S1 Informatika, Fakultas Teknik Universitas Bengkulu  
**Mata Kuliah:** Teknologi Internet of Things (IoT)  
**Repositori:** `https://github.com/auli4hafidzah-hue/Proyek-IOT-Kelompok-11`

---

## 1. Prinsip Desain Hierarki Topik
Struktur topik MQTT proyek **THERMOSENSE** dirancang mengikuti konvensi standar industri IoT dengan hierarki berbasis *namespace*, isolasi kelompok, identitas node, serta pemisahan jalur telemetri, status siklus hidup, aktuasi perintah, dan peringatan darurat:

```text
unib/<group_id>/<node_id>/<channel>[/<subchannel>]
```

### Aturan Penamaan:
1. **Huruf kecil & kebab-case:** Seluruh segmen topik menggunakan huruf kecil (`a-z`, `0-9`, `-`) tanpa spasi.
2. **Tanpa leading slash (`/`):** Tidak diawali `/` (misal `unib/...`, bukan `/unib/...`) agar tidak membentuk level kosong di awal hierarki.
3. **Isolasi Multi-Tenant (`<group_id>`):** Menggunakan `kelompok11` untuk mencegah bentrokan perintah maupun polusi data pada broker publik (`broker.hivemq.com`) maupun broker bersama kampus.
4. **Identitas Node (`<node_id>`):** Mengidentifikasi node fisik spesifik, misalnya `gh01` (node aktuator & sensor rumah kaca 1) atau `cuaca01` (node stasiun cuaca berdaya rendah).
5. **Pemisahan Telemetri vs Perintah vs Status vs Alert:** Memudahkan penerapan *Access Control List (ACL)* pada produksi (Minggu ke-12 / Lab-9), di mana node hanya boleh *publish* ke `telemetry`, `status`, `alert` dan hanya boleh *subscribe* ke `cmd/#`.

---

## 2. Peta Lengkap Topik MQTT THERMOSENSE (Kelompok 11)

| No | Topik Lengkap | Arah (Pub / Sub Node) | QoS | Retain | Deskripsi & Contoh Payload JSON |
|:--:|---|---|:---:|:---:|---|
| 1 | `unib/kelompok11/gh01/telemetry` | **Pub:** ESP32 / Sim<br>**Sub:** Backend, Monitor | `0` atau `1` | `false` | Data sensor berkala setiap 3 detik.<br>`{"node_id":"gh01","group_id":"kelompok11","seq":12,"temp_c":28.5,"air_hum_pct":70.0,"soil_mv":2185,"soil_moisture_pct":30.0,"pump_on":true,"pump_mode":"REMOTE_CMD","alert_active":false}` |
| 2 | `unib/kelompok11/gh01/status` | **Pub:** ESP32 / Broker LWT<br>**Sub:** Backend, Monitor | `1` | **`true`** | Status ketersediaan node (*Birth & LWT*).<br>Saat aktif: `{"node_id":"gh01","status":"online"}`<br>Saat putus mendadak (LWT): `{"node_id":"gh01","status":"offline","reason":"lwt"}` |
| 3 | `unib/kelompok11/gh01/cmd/pump` | **Pub:** Dashboard / MQTT Explorer<br>**Sub:** ESP32 | `1` | `false` | Perintah kendali pompa irigasi tetes (GPIO 26).<br>Payload teks `"ON"` / `"OFF"` atau JSON `{"pump":"ON"}` |
| 4 | `unib/kelompok11/gh01/alert` | **Pub:** ESP32 (C6 Auto-Dry)<br>**Sub:** Backend, Notifikasi | `1` | **`false`** | Peringatan darurat otonom ketika `soil_moisture_pct < 30.0` (C6). Tidak di-*retain* agar peringatan lama tidak terpicu ulang saat monitor baru gabung.<br>`{"node_id":"gh01","group_id":"kelompok11","alert":"SOIL_CRITICAL_DRY","soil_moisture_pct":24.5,"threshold_pct":30.0,"local_pump_action":"FORCED_ON","mqtt_connected":true}` |
| 5 | `unib/kelompok11/kebun-kopi-01/telemetry` | **Pub:** Python Simulator<br>**Sub:** Monitor CLI | `0/1/2` | `false` | Topik uji QoS 0/1/2 dari simulator Python `mqtt_device_sim.py`. |
| 6 | `unib/kelompok11/kebun-kopi-01/status` | **Pub:** Python Simulator / LWT<br>**Sub:** Monitor CLI | `1` | **`true`** | Topik uji LWT `--crash-after 15` dan penghapusan *Retained Message*. |

---

## 3. Strategi Wildcard untuk Monitoring & Edge Gateway

| Pola Langganan (*Topic Filter*) | Cakupan Topik yang Cocok | Kegunaan di Arsitektur THERMOSENSE |
|---|---|---|
| `unib/kelompok11/#` | Seluruh topik milik Kelompok 11 pada semua kedalaman | Digunakan oleh **MQTT Explorer** dan `mqtt_monitor_sub.py` untuk pemantauan menyeluruh. |
| `unib/kelompok11/+/telemetry` | `telemetry` dari semua node (`gh01`, `kebun-kopi-01`, dll.) | Digunakan oleh **Edge Gateway / Ingest Service** untuk menyimpan deret waktu sensor ke database. |
| `unib/kelompok11/+/status` | `status` online/offline (LWT) seluruh node Kelompok 11 | Digunakan oleh **Health Monitor Dashboard** untuk melacak perangkat yang mati mendadak. |
| `unib/kelompok11/+/alert` | Seluruh kejadian darurat dari semua node | Digunakan oleh **Alerting Service** (push notification / log insiden). |

---

## 4. Kebijakan QoS, Retained Flag, & LWT per Tipe Pesan

1. **Telemetri Periodik (`.../telemetry`):** Menggunakan `retain=false` karena data bersifat aliran waktu nyata (*time-series*). Untuk node berdaya rendah menggunakan QoS 0/1, sedangkan data penting dapat dinaikkan ke QoS 1.
2. **Status Kehadiran Node (`.../status`):** Wajib menggunakan `retain=true` dan `QoS=1` baik pada pesan kelahiran (*online*) maupun pada konfigurasi **Last Will and Testament (LWT)** (`offline`). Dengan `retain=true`, klien dashboard yang baru dibuka langsung mengetahui status terakhir node tanpa menunggu interval publikasi berikutnya.
3. **Peringatan Darurat (`.../alert`):** Wajib menggunakan `retain=false` sesuai spesifikasi Lab-4 C6 agar insiden historis tidak disalahartikan sebagai alarm aktif saat subscriber baru bergabung.
4. **Perintah Aktuator (`.../cmd/pump`):** Menggunakan `QoS=1` dan `retain=false` agar perintah sampai minimal satu kali tanpa menyebabkan pompa menyala otomatis dengan perintah usang saat ESP32 melakukan reboot.

---

## 5. Rencana Pengamanan Produksi (Roadmap Minggu Ke-12 / Lab-9)
Pada lingkungan laboratorium lokal Minggu ke-6, broker Mosquitto menggunakan `allow_anonymous true` pada port `1883`. Untuk implementasi produksi sistem **THERMOSENSE**, konfigurasi akan ditingkatkan menjadi:
- Enkripsi **TLS/SSL** pada port `8883`.
- Autentikasi berbasis **`password_file`** unik per node (`gh01`, `edge-gw`, `backend`).
- Pembatasan hak akses (**ACL File**) per topik:
  - `user gh01`: `write unib/kelompok11/gh01/#`, `read unib/kelompok11/gh01/cmd/#`
  - `user backend`: `read unib/kelompok11/#`, `write unib/kelompok11/+/cmd/#`
