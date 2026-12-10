// =====================================================================
// PRAKTIKUM MINGGU KE-6 (LAB-04) — TEKNOLOGI IOT FT UNIB
// KELOMPOK 11 (THERMOSENSE): MQTT PUB/SUB, QOS, RETAINED, LWT, & C6 ALERT
//
// Perangkat Keras (Wokwi / ESP32 DevKit v1):
// - DHT22 (Suhu & Kelembapan Udara) : GPIO 4
// - Potensiometer Lengas Tanah     : GPIO 34 (ADC1_CH6 - aman saat Wi-Fi aktif)
// - LED Irigasi Tetes + Relai      : GPIO 26 (Output)
//
// Kaidah Lab-4:
// - Isolasi topik publik: unib/kelompok11/gh01/...
// - mqtt.setBufferSize(512) (PubSubClient default 256 B terlalu kecil)
// - LWT terdaftar pada paket CONNECT (willQoS=1, willRetain=true)
// - C6 Auto-Dry Alert: soil_moisture_pct < 30.0 -> pub .../alert (retain=false)
//   dan nyalakan pompa secara lokal meskipun server tidak mengirim perintah.
// =====================================================================

#include <Arduino.h>
#include <WiFi.h>
#include <PubSubClient.h>
#include <DHT.h>
#include <ArduinoJson.h>

// --- 1. Konfigurasi Wi-Fi & Broker MQTT ---
const char* WIFI_SSID = "Wokwi-GUEST";
const char* WIFI_PASS = "";

// Gunakan "broker.hivemq.com" untuk simulasi Wokwi Web, atau "host.wokwi.internal" /
// IP lokal host saat terhubung ke Docker Mosquitto melalui Wokwi IoT Gateway.
const char* MQTT_HOST = "broker.hivemq.com";
const uint16_t MQTT_PORT = 1883;
const uint16_t MQTT_KEEPALIVE_SEC = 15;

// --- 2. Identitas Kelompok & Hierarki Topik Terisolasi ---
const char* GROUP_ID = "kelompok11";
const char* NODE_ID  = "gh01";

String topicTelemetry;
String topicStatus;
String topicCmdPump;
String topicAlert;

// --- 3. Alokasi Pin Perangkat Keras ESP32 ---
#define PIN_DHT         4
#define TIPE_DHT        DHT22
#define PIN_SOIL_ADC1   34
#define PIN_LED_PUMP    26

// --- 4. Kalibrasi Sensor Tanah & Filter Moving Average ---
const int MV_TANAH_KERING = 2650; // 0% lengas
const int MV_TANAH_BASAH  = 1100; // 100% lengas
const int UKURAN_FILTER   = 5;

const float AMBANG_KERING_DARURAT = 30.0f; // Ambang C6 (< 30.0% memicu alert & pompa lokal)
const unsigned long INTERVAL_TELEMETRI_MS = 3000;
const unsigned long INTERVAL_RECONNECT_MS = 5000;
const unsigned long INTERVAL_ALERT_ULANG_MS = 10000;

DHT dht(PIN_DHT, TIPE_DHT);
WiFiClient wifiClient;
PubSubClient mqtt(wifiClient);

// Buffer Moving Average
int bufferMv[UKURAN_FILTER] = {0};
int indeksFilter = 0;
bool filterPenuh = false;

// State Kendali Pompa & C6 Alert
bool remotePumpCmd = false;
bool localDryOverride = false;
bool pumpState = false;
bool dryAlertActive = false;

unsigned long seqCounter = 0;
unsigned long lastTelemetryMs = 0;
unsigned long lastMqttReconnectMs = 0;
unsigned long lastAlertPublishMs = 0;

// Membaca tegangan tanah terkalibrasi (mV) dengan Moving Average Filter N=5
int bacaSoilMilliVoltsTerfilter() {
  int mvRaw = analogReadMilliVolts(PIN_SOIL_ADC1);
  bufferMv[indeksFilter] = mvRaw;
  indeksFilter = (indeksFilter + 1) % UKURAN_FILTER;
  if (indeksFilter == 0) {
    filterPenuh = true;
  }

  int jumlahSampel = filterPenuh ? UKURAN_FILTER : indeksFilter;
  long total = 0;
  for (int i = 0; i < jumlahSampel; i++) {
    total += bufferMv[i];
  }
  return (jumlahSampel > 0) ? (int)(total / jumlahSampel) : mvRaw;
}

float konversiSoilPersen(int soilMv) {
  float pct = (float)(MV_TANAH_KERING - soilMv) * 100.0f /
              (float)(MV_TANAH_KERING - MV_TANAH_BASAH);
  return constrain(pct, 0.0f, 100.0f);
}

void terapkanAktuatorPompa() {
  // Prioritas keselamatan lokal C6: jika kondisi kering darurat aktif, pompa tetap ON
  pumpState = localDryOverride || remotePumpCmd;
  digitalWrite(PIN_LED_PUMP, pumpState ? HIGH : LOW);
}

// Callback pesan masuk dari topik kendali (.../cmd/pump)
void mqttCallback(char* topic, byte* payload, unsigned int length) {
  String topicStr(topic);
  String msg;
  msg.reserve(length + 1);
  for (unsigned int i = 0; i < length; i++) {
    msg += (char)payload[i];
  }
  msg.trim();

  Serial.printf("[MQTT RX] Topic: %s | Payload: %s\n", topicStr.c_str(), msg.c_str());

  if (topicStr == topicCmdPump) {
    String cmdUpper = msg;
    cmdUpper.toUpperCase();

    // Dukung payload teks ("ON"/"OFF") maupun JSON ({"pump":"ON"} / {"cmd":"ON"})
    if (msg.startsWith("{")) {
      JsonDocument doc;
      if (deserializeJson(doc, msg) == DeserializationError::Ok) {
        const char* val = doc["pump"] | doc["cmd"] | "";
        cmdUpper = String(val);
        cmdUpper.toUpperCase();
      }
    }

    if (cmdUpper == "ON" || cmdUpper == "1" || cmdUpper == "TRUE") {
      remotePumpCmd = true;
      Serial.println("[CMD] Perintah MQTT: Pompa Irigasi -> ON");
    } else if (cmdUpper == "OFF" || cmdUpper == "0" || cmdUpper == "FALSE") {
      remotePumpCmd = false;
      if (localDryOverride) {
        Serial.println("[CMD WARN] Perintah OFF diterima, namun C6 Dry-Alert lokal menahan pompa tetap ON!");
      } else {
        Serial.println("[CMD] Perintah MQTT: Pompa Irigasi -> OFF");
      }
    }
    terapkanAktuatorPompa();
  }
}

void ensureWifiConnectedNonBlocking() {
  if (WiFi.status() == WL_CONNECTED) return;

  static unsigned long lastWifiAttemptMs = 0;
  unsigned long now = millis();
  if (now - lastWifiAttemptMs >= 5000) {
    lastWifiAttemptMs = now;
    Serial.printf("[WIFI] Menghubungkan ke %s...\n", WIFI_SSID);
    WiFi.begin(WIFI_SSID, WIFI_PASS);
  }
}

// Listing 2: Pola Koneksi Non-Blocking + LWT + Retained pada ESP32
bool reconnectMqttNonBlocking() {
  if (WiFi.status() != WL_CONNECTED) return false;

  String clientId = String("unib-") + GROUP_ID + "-" + NODE_ID;
  String lwtMsg = String("{\"node_id\":\"") + NODE_ID +
                  "\",\"status\":\"offline\",\"reason\":\"lwt\"}";

  Serial.printf("[MQTT] Menghubungkan ke %s:%u sebagai %s...\n",
                MQTT_HOST, MQTT_PORT, clientId.c_str());

  // Daftarkan LWT pada paket CONNECT (willQoS=1, willRetain=true)
  if (mqtt.connect(clientId.c_str(), topicStatus.c_str(), 1, true, lwtMsg.c_str())) {
    String onlineMsg = String("{\"node_id\":\"") + NODE_ID +
                       "\",\"status\":\"online\"}";
    mqtt.publish(topicStatus.c_str(), onlineMsg.c_str(), true); // Status ONLINE Retained
    mqtt.subscribe(topicCmdPump.c_str(), 1);                    // Subscribe ulang saat reconnect!
    Serial.printf("[MQTT] Terhubung! Status ONLINE (Retained) & Subscribe: %s\n",
                  topicCmdPump.c_str());
    return true;
  }

  Serial.printf("[MQTT] Gagal konek (rc=%d), coba lagi dalam 5 detik...\n", mqtt.state());
  return false;
}

// C6 — Mencipta: Peringatan Kering Otomatis & Aktuasi Pompa Lokal Mandiri
void evaluasiPeringatanKeringC6(float soilMoisturePct) {
  unsigned long now = millis();

  if (soilMoisturePct < AMBANG_KERING_DARURAT) {
    bool baruMasukDarurat = !dryAlertActive;
    dryAlertActive = true;
    localDryOverride = true;
    terapkanAktuatorPompa();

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

      Serial.printf("[C6 LOCAL FAIL-SAFE] Lengas %.1f%% < %.1f%% -> Pompa ON lokal! Payload: %s\n",
                    soilMoisturePct, AMBANG_KERING_DARURAT, alertPayload);

      // Publikasikan ke topik .../alert dengan bendera retain=false
      if (mqtt.connected()) {
        bool ok = mqtt.publish(topicAlert.c_str(), alertPayload, false);
        Serial.printf("[C6 MQTT ALERT] Publish ke %s (retain=false): %s\n",
                      topicAlert.c_str(), ok ? "SUKSES" : "GAGAL");
      }
    }
  } else if (dryAlertActive) {
    // Keluar dari kondisi kering darurat saat lengas kembali >= 30.0%
    dryAlertActive = false;
    localDryOverride = false;
    terapkanAktuatorPompa();
    Serial.printf("[C6 RECOVERY] Lengas pulih (%.1f%% >= %.1f%%), kembali ke kendali normal.\n",
                  soilMoisturePct, AMBANG_KERING_DARURAT);
  }
}

void publishTelemetri(float tempC, float airHumPct, int soilMv, float soilPct) {
  seqCounter++;

  JsonDocument doc;
  doc["node_id"] = NODE_ID;
  doc["group_id"] = GROUP_ID;
  doc["seq"] = seqCounter;
  doc["temp_c"] = round(tempC * 10.0f) / 10.0f;
  doc["air_hum_pct"] = round(airHumPct * 10.0f) / 10.0f;
  doc["soil_mv"] = soilMv;
  doc["soil_moisture_pct"] = round(soilPct * 10.0f) / 10.0f;
  doc["pump_on"] = pumpState;
  doc["pump_mode"] = localDryOverride ? "LOCAL_AUTO_DRY_ALERT" : "REMOTE_CMD";
  doc["alert_active"] = dryAlertActive;

  char payload[320];
  serializeJson(doc, payload, sizeof(payload));

  Serial.printf("[TELEMETRI] %s\n", payload);

  if (mqtt.connected()) {
    mqtt.publish(topicTelemetry.c_str(), payload, false);
  }
}

void setup() {
  Serial.begin(115200);
  delay(200);

  String baseTopic = String("unib/") + GROUP_ID + "/" + NODE_ID;
  topicTelemetry = baseTopic + "/telemetry";
  topicStatus    = baseTopic + "/status";
  topicCmdPump   = baseTopic + "/cmd/pump";
  topicAlert     = baseTopic + "/alert";

  pinMode(PIN_SOIL_ADC1, INPUT);
  pinMode(PIN_LED_PUMP, OUTPUT);
  digitalWrite(PIN_LED_PUMP, LOW);

  analogReadResolution(12);
  analogSetPinAttenuation(PIN_SOIL_ADC1, ADC_11db);
  dht.begin();

  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASS);

  mqtt.setServer(MQTT_HOST, MQTT_PORT);
  mqtt.setKeepAlive(MQTT_KEEPALIVE_SEC);
  mqtt.setBufferSize(512); // Wajib >= 512 B untuk payload JSON Lab-4
  mqtt.setCallback(mqttCallback);

  Serial.println("==========================================================");
  Serial.println("  THERMOSENSE KELOMPOK 11 — LAB-4 MQTT MOSQUITTO & LWT");
  Serial.printf("  Base Topic: %s/#\n", baseTopic.c_str());
  Serial.println("==========================================================");
}

void loop() {
  ensureWifiConnectedNonBlocking();

  if (WiFi.status() == WL_CONNECTED) {
    if (!mqtt.connected()) {
      unsigned long now = millis();
      if (now - lastMqttReconnectMs >= INTERVAL_RECONNECT_MS) {
        lastMqttReconnectMs = now;
        reconnectMqttNonBlocking();
      }
    } else {
      mqtt.loop();
    }
  }

  // Akuisisi sensor & evaluasi C6 tetap berjalan real-time walau broker offline
  unsigned long now = millis();
  if (now - lastTelemetryMs >= INTERVAL_TELEMETRI_MS) {
    lastTelemetryMs = now;

    int soilMv = bacaSoilMilliVoltsTerfilter();
    float soilPct = konversiSoilPersen(soilMv);

    float tempC = dht.readTemperature();
    float airHum = dht.readHumidity();
    if (isnan(tempC)) tempC = 27.5f;
    if (isnan(airHum)) airHum = 72.0f;

    evaluasiPeringatanKeringC6(soilPct);
    publishTelemetri(tempC, airHum, soilMv, soilPct);
  }
}
