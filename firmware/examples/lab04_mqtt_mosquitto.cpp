// =====================================================================
// PRAKTIKUM MINGGU KE-6 (LAB-04) — TEKNOLOGI IOT FT UNIB
// KELOMPOK 11 (THERMOSENSE): MQTT PUB/SUB, QOS, RETAINED, LWT, & C6 ALERT
//
// Arsip contoh program Lab-04 (salinan sinkron dengan firmware/src/main.cpp)
// =====================================================================

#include <Arduino.h>
#include <WiFi.h>
#include <PubSubClient.h>
#include <DHT.h>
#include <ArduinoJson.h>

const char* WIFI_SSID = "Wokwi-GUEST";
const char* WIFI_PASS = "";
const char* MQTT_HOST = "broker.hivemq.com";
const uint16_t MQTT_PORT = 1883;
const uint16_t MQTT_KEEPALIVE_SEC = 15;

const char* GROUP_ID = "kelompok11";
const char* NODE_ID  = "gh01";

String topicTelemetry;
String topicStatus;
String topicCmdPump;
String topicAlert;

#define PIN_DHT         4
#define TIPE_DHT        DHT22
#define PIN_SOIL_ADC1   34
#define PIN_LED_PUMP    26

const int MV_TANAH_KERING = 2650;
const int MV_TANAH_BASAH  = 1100;
const int UKURAN_FILTER   = 5;
const float AMBANG_KERING_DARURAT = 30.0f;

const unsigned long INTERVAL_TELEMETRI_MS = 3000;
const unsigned long INTERVAL_RECONNECT_MS = 5000;
const unsigned long INTERVAL_ALERT_ULANG_MS = 10000;

DHT dht(PIN_DHT, TIPE_DHT);
WiFiClient wifiClient;
PubSubClient mqtt(wifiClient);

int bufferMv[UKURAN_FILTER] = {0};
int indeksFilter = 0;
bool filterPenuh = false;

bool remotePumpCmd = false;
bool localDryOverride = false;
bool pumpState = false;
bool dryAlertActive = false;

unsigned long seqCounter = 0;
unsigned long lastTelemetryMs = 0;
unsigned long lastMqttReconnectMs = 0;
unsigned long lastAlertPublishMs = 0;

int bacaSoilMilliVoltsTerfilter() {
  int mvRaw = analogReadMilliVolts(PIN_SOIL_ADC1);
  bufferMv[indeksFilter] = mvRaw;
  indeksFilter = (indeksFilter + 1) % UKURAN_FILTER;
  if (indeksFilter == 0) filterPenuh = true;

  int jumlahSampel = filterPenuh ? UKURAN_FILTER : indeksFilter;
  long total = 0;
  for (int i = 0; i < jumlahSampel; i++) total += bufferMv[i];
  return (jumlahSampel > 0) ? (int)(total / jumlahSampel) : mvRaw;
}

float konversiSoilPersen(int soilMv) {
  float pct = (float)(MV_TANAH_KERING - soilMv) * 100.0f /
              (float)(MV_TANAH_KERING - MV_TANAH_BASAH);
  return constrain(pct, 0.0f, 100.0f);
}

void terapkanAktuatorPompa() {
  pumpState = localDryOverride || remotePumpCmd;
  digitalWrite(PIN_LED_PUMP, pumpState ? HIGH : LOW);
}

void mqttCallback(char* topic, byte* payload, unsigned int length) {
  String topicStr(topic);
  String msg;
  msg.reserve(length + 1);
  for (unsigned int i = 0; i < length; i++) msg += (char)payload[i];
  msg.trim();

  if (topicStr == topicCmdPump) {
    String cmdUpper = msg;
    cmdUpper.toUpperCase();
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
    } else if (cmdUpper == "OFF" || cmdUpper == "0" || cmdUpper == "FALSE") {
      remotePumpCmd = false;
    }
    terapkanAktuatorPompa();
  }
}

void ensureWifiConnectedNonBlocking() {
  if (WiFi.status() == WL_CONNECTED) return;
  static unsigned long lastWifiAttemptMs = 0;
  if (millis() - lastWifiAttemptMs >= 5000) {
    lastWifiAttemptMs = millis();
    WiFi.begin(WIFI_SSID, WIFI_PASS);
  }
}

bool reconnectMqttNonBlocking() {
  if (WiFi.status() != WL_CONNECTED) return false;
  String clientId = String("unib-") + GROUP_ID + "-" + NODE_ID;
  String lwtMsg = String("{\"node_id\":\"") + NODE_ID +
                  "\",\"status\":\"offline\",\"reason\":\"lwt\"}";
  if (mqtt.connect(clientId.c_str(), topicStatus.c_str(), 1, true, lwtMsg.c_str())) {
    String onlineMsg = String("{\"node_id\":\"") + NODE_ID +
                       "\",\"status\":\"online\"}";
    mqtt.publish(topicStatus.c_str(), onlineMsg.c_str(), true);
    mqtt.subscribe(topicCmdPump.c_str(), 1);
    return true;
  }
  return false;
}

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
  Serial.println(payload);
  if (mqtt.connected()) {
    mqtt.publish(topicTelemetry.c_str(), payload, false);
  }
}

void setup() {
  Serial.begin(115200);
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
  mqtt.setBufferSize(512);
  mqtt.setCallback(mqttCallback);
}

void loop() {
  ensureWifiConnectedNonBlocking();
  if (WiFi.status() == WL_CONNECTED) {
    if (!mqtt.connected()) {
      if (millis() - lastMqttReconnectMs >= INTERVAL_RECONNECT_MS) {
        lastMqttReconnectMs = millis();
        reconnectMqttNonBlocking();
      }
    } else {
      mqtt.loop();
    }
  }
  if (millis() - lastTelemetryMs >= INTERVAL_TELEMETRI_MS) {
    lastTelemetryMs = millis();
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
