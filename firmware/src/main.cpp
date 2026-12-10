// THERMOSENSE greenhouse controller: soil moisture, pump relay, DHT22 and fan.
#include <Arduino.h>
#include <DHT.h>
#include <Wire.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>

constexpr uint8_t PIN_DHT = 4;
constexpr uint8_t PIN_SOIL = 34;       // ADC1, input only
constexpr uint8_t PIN_PUMP_RELAY = 26;
constexpr uint8_t PIN_PUMP_LED = 27;   // Separate indicator, always mirrors logical pump state
constexpr uint8_t PIN_FAN_LED = 18;
constexpr uint8_t PIN_MODE_BUTTON = 15; // Active-low momentary pushbutton
constexpr uint8_t PIN_I2C_SDA = 21;
constexpr uint8_t PIN_I2C_SCL = 22;
constexpr uint8_t OLED_ADDRESS = 0x3C;
constexpr uint8_t OLED_WIDTH = 128;
constexpr uint8_t OLED_HEIGHT = 64;
constexpr uint8_t DHT_TYPE = DHT22;

// Calibrate these using the sensor's measured voltage in dry and saturated soil.
// Most capacitive probes produce a higher voltage when dry.
constexpr int SOIL_DRY_MV = 2650;
constexpr int SOIL_WET_MV = 1100;
constexpr float PUMP_ON_BELOW_PCT = 35.0f;
constexpr float PUMP_OFF_AT_OR_ABOVE_PCT = 60.0f;
constexpr bool RELAY_ACTIVE_LOW = false; // Set true only for an active-low relay board.
constexpr uint32_t REPORT_INTERVAL_MS = 2000;
constexpr uint32_t BUTTON_DEBOUNCE_MS = 40;
constexpr uint32_t BUTTON_LONG_PRESS_MS = 1500;
constexpr size_t FILTER_SIZE = 5;

DHT dht(PIN_DHT, DHT_TYPE);
Adafruit_SSD1306 display(OLED_WIDTH, OLED_HEIGHT, &Wire, -1);
uint16_t soilSamples[FILTER_SIZE] = {};
size_t nextSample = 0;
size_t sampleCount = 0;
bool pumpOn = false;
uint32_t lastReport = 0;
uint32_t relaySwitches = 0;
bool oledReady = false;
bool manualMode = false;
bool buttonRawPressed = false;
bool buttonStablePressed = false;
bool longPressHandled = false;
uint32_t buttonLastChange = 0;
uint32_t buttonPressedAt = 0;

uint16_t readFilteredSoilMillivolts() {
  soilSamples[nextSample] = analogReadMilliVolts(PIN_SOIL);
  nextSample = (nextSample + 1) % FILTER_SIZE;
  if (sampleCount < FILTER_SIZE) ++sampleCount;

  uint32_t sum = 0;
  for (size_t i = 0; i < sampleCount; ++i) sum += soilSamples[i];
  return static_cast<uint16_t>(sum / sampleCount);
}

float moisturePercent(uint16_t millivolts) {
  // Inverse mapping: dry calibration -> 0%, wet calibration -> 100%.
  const float pct = 100.0f * (SOIL_DRY_MV - millivolts)
                  / static_cast<float>(SOIL_DRY_MV - SOIL_WET_MV);
  return constrain(pct, 0.0f, 100.0f);
}

void setPump(bool on) {
  if (pumpOn == on) return;
  pumpOn = on;
  ++relaySwitches;
  const uint8_t pinLevel = (pumpOn != RELAY_ACTIVE_LOW) ? HIGH : LOW;
  digitalWrite(PIN_PUMP_RELAY, pinLevel);
  digitalWrite(PIN_PUMP_LED, pumpOn ? HIGH : LOW);
  Serial.printf("[PUMP] %s | soil state changed | relay_switches=%lu\n",
                pumpOn ? "ON (indicator LED should light)" : "OFF (indicator LED should be dark)",
                static_cast<unsigned long>(relaySwitches));
}

void handleModeButton(float soilPct) {
  const uint32_t now = millis();
  const bool rawPressed = digitalRead(PIN_MODE_BUTTON) == LOW;

  if (rawPressed != buttonRawPressed) {
    buttonRawPressed = rawPressed;
    buttonLastChange = now;
  }

  if (now - buttonLastChange >= BUTTON_DEBOUNCE_MS && rawPressed != buttonStablePressed) {
    buttonStablePressed = rawPressed;
    if (buttonStablePressed) {
      buttonPressedAt = now;
      longPressHandled = false;
    } else if (!longPressHandled) {
      manualMode = true;
      setPump(!pumpOn);
      Serial.printf("[MODE] MANUAL override; pump=%s. Hold button 1.5 s for AUTO.\n",
                    pumpOn ? "ON" : "OFF");
    }
  }

  if (buttonStablePressed && !longPressHandled && now - buttonPressedAt >= BUTTON_LONG_PRESS_MS) {
    manualMode = false;
    longPressHandled = true;
    Serial.println("[MODE] AUTO control resumed.");
    if (soilPct < PUMP_ON_BELOW_PCT) setPump(true);
    else if (soilPct >= PUMP_OFF_AT_OR_ABOVE_PCT) setPump(false);
  }
}

void setup() {
  Serial.begin(115200);
  pinMode(PIN_SOIL, INPUT);
  pinMode(PIN_PUMP_RELAY, OUTPUT);
  pinMode(PIN_PUMP_LED, OUTPUT);
  digitalWrite(PIN_PUMP_RELAY, RELAY_ACTIVE_LOW ? HIGH : LOW);
  digitalWrite(PIN_PUMP_LED, LOW);
  pinMode(PIN_FAN_LED, OUTPUT);
  pinMode(PIN_MODE_BUTTON, INPUT_PULLUP);
  Wire.begin(PIN_I2C_SDA, PIN_I2C_SCL);
  analogReadResolution(12);
  analogSetPinAttenuation(PIN_SOIL, ADC_11db);
  dht.begin();
  oledReady = display.begin(SSD1306_SWITCHCAPVCC, OLED_ADDRESS);
  if (oledReady) {
    display.clearDisplay();
    display.setTextColor(SSD1306_WHITE);
    display.setTextSize(1);
    display.setCursor(0, 0);
    display.println("THERMOSENSE");
    display.println("Greenhouse starting...");
    display.display();
  } else {
    Serial.println("[OLED] SSD1306 not found at 0x3C; check SDA=21, SCL=22, VCC and GND.");
  }
  Serial.println("THERMOSENSE greenhouse controller ready");
  Serial.printf("Calibration: dry=%d mV, wet=%d mV; pump ON < %.0f%%, OFF >= %.0f%%\n",
                SOIL_DRY_MV, SOIL_WET_MV, PUMP_ON_BELOW_PCT, PUMP_OFF_AT_OR_ABOVE_PCT);
  Serial.println("Pump relay is GPIO26; separate status LED on GPIO27 always follows logical pump state.");
}

void loop() {
  const uint16_t soilMv = readFilteredSoilMillivolts();
  const float soilPct = moisturePercent(soilMv);
  handleModeButton(soilPct);

  // Hysteresis: in the 35–60% deadband, keep the previous relay state.
  // Thus a pump started while dry stays on until the reading reaches 60%.
  if (!manualMode) {
    if (soilPct < PUMP_ON_BELOW_PCT) setPump(true);
    else if (soilPct >= PUMP_OFF_AT_OR_ABOVE_PCT) setPump(false);
  }

  // Ventilation output follows air temperature: 28 C -> 0%, 38 C -> 100%.
  if (millis() - lastReport >= REPORT_INTERVAL_MS) {
    lastReport = millis();
    const float humidity = dht.readHumidity();
    const float temperature = dht.readTemperature();
    const float fanPct = isnan(temperature)
                       ? 0.0f
                       : constrain((temperature - 28.0f) * 10.0f, 0.0f, 100.0f);
    analogWrite(PIN_FAN_LED, static_cast<uint8_t>(fanPct * 2.55f));

    if (oledReady) {
      display.clearDisplay();
      display.setCursor(0, 0);
      display.setTextSize(1);
      display.println("THERMOSENSE");
      display.printf("Soil: %.1f%% (%u mV)\n", soilPct, soilMv);
      if (!isnan(temperature) && !isnan(humidity)) {
        display.printf("Air: %.1f C  %.0f%%\n", temperature, humidity);
      } else {
        display.println("Air: sensor error");
      }
      display.printf("Pump: %s (%s)\n", pumpOn ? "ON" : "OFF", manualMode ? "MANUAL" : "AUTO");
      display.printf("Fan: %.0f%%\n", fanPct);
      display.printf("OFF at soil >= %.0f%%", PUMP_OFF_AT_OR_ABOVE_PCT);
      display.display();
    }

    Serial.printf("[Sensor] soil=%u mV, moisture=%.1f%%, pump=%s, LED=%s, fan=%.0f%%\n",
                  soilMv, soilPct, pumpOn ? "ON" : "OFF", pumpOn ? "ON" : "OFF", fanPct);
    if (!isnan(temperature) && !isnan(humidity)) {
      Serial.printf("[Air] temperature=%.1f C, humidity=%.1f%%\n", temperature, humidity);
    } else {
      Serial.println("[DHT22] Read failed; check power, data pin and sensor model.");
    }
    if (soilMv < 100 || soilMv > 3200) {
      Serial.println("[CALIBRATION] Soil voltage is near an ADC rail; check SIG/VCC/GND wiring and calibrate dry/wet endpoints.");
    }
  }
  delay(50);
}
