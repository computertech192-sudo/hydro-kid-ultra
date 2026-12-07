#include <Arduino.h>
#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <HTTPClient.h>
#include <Preferences.h>
#include "HX711.h"
#include "secrets.h"

const char* WIFI_SSID     = WIFI_SSID_VALUE;
const char* WIFI_PASSWORD = WIFI_PASSWORD_VALUE;
const char* DEVICE_KEY    = DEVICE_KEY_VALUE;
const char* API_URL       = "https://hydrokitultra.vercel.app/api/weight";

#define DT_PIN  16
#define SCK_PIN 17

HX711 scale;
WiFiClientSecure secureClient;
Preferences prefs;

float calibrationFactor = 420.0f;
float lastVal = -1000, lastSent = -1000;
int stableCount = 0;
unsigned long lastWifiTry = 0;

bool connectWiFi() {
  WiFi.disconnect(true);
  delay(200);
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  Serial.print("Connecting to Wi-Fi");
  int tries = 0;
  while (WiFi.status() != WL_CONNECTED && tries < 40) {
    delay(500);
    Serial.print(".");
    tries++;
  }
  if (WiFi.status() == WL_CONNECTED) {
    Serial.println("\nConnected! IP: " + WiFi.localIP().toString());
    return true;
  }
  Serial.println("\nWi-Fi failed. Check name/password, 2.4 GHz, WPA2.");
  return false;
}

int sendWeight(float g) {
  HTTPClient http;
  http.begin(secureClient, API_URL);
  http.addHeader("Content-Type", "application/json");
  http.addHeader("X-Device-Key", DEVICE_KEY);
  http.setTimeout(10000);
  String body = "{\"weight_g\":" + String(g, 1) + "}";
  int code = http.POST(body);
  http.end();
  return code;
}

void handleSerial() {
  if (!Serial.available()) return;
  String cmd = Serial.readStringUntil('\n');
  cmd.trim();
  if (cmd == "t") {                        // tare with EMPTY coaster
    scale.tare();
    lastSent = -1000;
    Serial.println("Tared.");
  } else if (cmd.startsWith("c")) {        // c500 = known weight 500 g
    float known = cmd.substring(1).toFloat();
    if (known > 0) {
      scale.set_scale();
      float raw = scale.get_units(15);
      calibrationFactor = raw / known;
      scale.set_scale(calibrationFactor);
      prefs.putFloat("cal", calibrationFactor);
      Serial.printf("Calibrated. Factor = %.2f (saved)\n", calibrationFactor);
    }
  }
}

void setup() {
  Serial.begin(115200);
  secureClient.setInsecure();              // fine for a demo

  prefs.begin("hydrokid", false);
  calibrationFactor = prefs.getFloat("cal", 420.0f);

  scale.begin(DT_PIN, SCK_PIN);
  scale.set_scale(calibrationFactor);

  Serial.println("Checking HX711...");
  if (!scale.wait_ready_timeout(3000))
    Serial.println("HX711 NOT FOUND - check DT=16, SCK=17, VCC, GND");

  Serial.println("Keep the coaster EMPTY...");
  delay(3000);
  scale.tare();
  Serial.println("Ready. Commands: t = tare, c500 = calibrate with 500 g");

  connectWiFi();
}

void loop() {
  handleSerial();

  // retry Wi-Fi only every 15 s so readings keep running
  if (WiFi.status() != WL_CONNECTED) {
    if (millis() - lastWifiTry > 15000) {
      lastWifiTry = millis();
      connectWiFi();
    }
  }

  if (scale.is_ready()) {
    float g = scale.get_units(5);
    if (g < 0) g = 0;
    Serial.printf("Weight: %.1f g\n", g);

    stableCount = (fabs(g - lastVal) < 3) ? stableCount + 1 : 0;
    lastVal = g;

    // send only steady readings with a bottle on the coaster
    if (WiFi.status() == WL_CONNECTED && stableCount >= 3 && g > 15 && fabs(g - lastSent) >= 2) {
      int code = sendWeight(g);
      Serial.printf("Sent %.1f g -> HTTP %d\n", g, code);
      if (code == 200) lastSent = g;
    }
  }
  delay(500);
}
