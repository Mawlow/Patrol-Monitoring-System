/*
 * Patrol Monitoring System - ESP32 SENDER (Arduino IDE)
 * 
 * Hardware: ESP32 DevKit + LoRa SX1278 (433 MHz) + GPS NEO-6M + Emergency Button + LED
 * 
 * Logic:
 *   - Reads GPS continuously (NMEA from NEO-6M via UART2)
 *   - On button long-press (2.5 sec): sends "device_id,lat,lon,alert_type" over LoRa
 *   - If LoRa send fails and WiFi is configured: falls back to WiFi POST to Flask /api/emergency
 *   - Periodically sends GPS position to Flask /api/track over WiFi for live map tracking
 *   - LED blinks on emergency send
 *
 * Arduino IDE setup:
 *   Board: "ESP32 Dev Module"
 *   Libraries needed (install via Library Manager):
 *     - LoRa by Sandeep Mistry (search "LoRa")
 *     - TinyGPSPlus by Mikalhart (search "TinyGPSPlus")
 *     - WiFi (built-in with ESP32 board package)
 *     - HTTPClient (built-in with ESP32 board package)
 *
 * Wiring (must match receiver LoRa settings):
 *   LoRa SX1278:  NSS=5, RST=14, DIO0=4, SCK=18, MISO=19, MOSI=23
 *   GPS NEO-6M:   TX->GPIO16(RX), RX->GPIO17(TX)
 *   Button:       GPIO15 to GND (internal pull-up)
 *   LED:          GPIO2 (built-in, active LOW on most boards)
 */

#include <math.h>
#include <SPI.h>
#include <LoRa.h>
#include <TinyGPSPlus.h>
#include <WiFi.h>
#include <HTTPClient.h>

// ========================== CONFIGURATION ==========================
// Edit these to match your setup. Must match receiver for LoRa settings.

// LoRa pins and radio config (must match receiver)
#define LORA_SS_PIN     5
#define LORA_RST_PIN    14
#define LORA_DIO0_PIN   4
#define LORA_FREQ_HZ    433E6   // 433 MHz (match receiver)
#define LORA_SYNC_WORD  0x12
#define LORA_SF         10      // Spreading factor 7-12 (10 = good range)
#define LORA_BW         125E3   // Bandwidth Hz (125 kHz)
#define LORA_CODING_RATE 8      // Coding rate denominator 5-8 (4/8 = robust)
#define LORA_TX_POWER   17      // TX power dBm (2-17)

// Device identity
const char* DEVICE_ID   = "patrol_01";
const char* ALERT_TYPE  = "patrol_emergency";
#define LONG_PRESS_MS   2500

// GPS pins (ESP32 UART2)
#define GPS_RX_PIN      16      // ESP32 RX <- GPS TX
#define GPS_TX_PIN      17      // ESP32 TX -> GPS RX

// Button and LED
#define BUTTON_PIN      15
#define LED_PIN         2
#define LED_ACTIVE_LOW  true    // true for most ESP32 built-in LEDs

// WiFi (for alert fallback + live tracking)
const char* WIFI_SSID   = "ZTE_2.4G_2hDpYx";
const char* WIFI_PASS   = "dniZYDVK";

// Flask server URL for emergency alerts (WiFi fallback). Set to "" to disable.
const char* FLASK_URL   = "http://192.168.1.100:5000/api/emergency";

// Flask server URL for live tracking. Set to "" to disable.
const char* TRACK_URL   = "http://192.168.1.100:5000/api/track";

// Live tracking: max interval when stationary; also sends sooner when GPS moves TRACKING_MOVE_METERS (0 = disable)
#define TRACKING_INTERVAL_SEC 8
#define TRACKING_MIN_INTERVAL_SEC 3
#define TRACKING_MOVE_METERS 18

// ======================== END CONFIGURATION ========================

TinyGPSPlus gps;
HardwareSerial gpsSerial(2);

double lat = 0.0, lon = 0.0;
bool buttonWasDown = false;
unsigned long buttonPressedAt = 0;
bool sentThisPress = false;
unsigned long lastTrackAttemptMs = 0;
unsigned long lastTrackSuccessMs = 0;
double lastSentLat = 0.0, lastSentLon = 0.0;
bool hasSentTrack = false;

static double haversineM(double la1, double lo1, double la2, double lo2) {
  const double R = 6371000.0;
  const double DEG = 0.017453292519943295;
  double r1 = la1 * DEG;
  double r2 = la2 * DEG;
  double dLa = (la2 - la1) * DEG;
  double dLo = (lo2 - lo1) * DEG;
  double s = sin(dLa * 0.5) * sin(dLa * 0.5) + cos(r1) * cos(r2) * sin(dLo * 0.5) * sin(dLo * 0.5);
  return 2.0 * R * asin(fmin(1.0, sqrt(s)));
}

void ledOn() {
  digitalWrite(LED_PIN, LED_ACTIVE_LOW ? LOW : HIGH);
}

void ledOff() {
  digitalWrite(LED_PIN, LED_ACTIVE_LOW ? HIGH : LOW);
}

void ledBlink(int times, int onMs, int offMs) {
  for (int i = 0; i < times; i++) {
    ledOn();
    delay(onMs);
    ledOff();
    delay(offMs);
  }
}

bool wifiConnect(unsigned long timeoutMs = 8000) {
  if (strlen(WIFI_SSID) == 0) return false;
  if (WiFi.status() == WL_CONNECTED) return true;

  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  unsigned long start = millis();
  while (WiFi.status() != WL_CONNECTED && (millis() - start) < timeoutMs) {
    delay(250);
  }
  if (WiFi.status() == WL_CONNECTED) {
    Serial.print("WiFi connected: ");
    Serial.println(WiFi.localIP());
    return true;
  }
  Serial.println("WiFi connect timeout");
  return false;
}

bool httpPost(const char* url, const String& body) {
  if (!wifiConnect()) return false;
  HTTPClient http;
  http.begin(url);
  http.addHeader("Content-Type", "application/json");
  int code = http.POST(body);
  http.end();
  Serial.printf("POST %s -> %d\n", url, code);
  return (code >= 200 && code < 300);
}

void readGPS() {
  while (gpsSerial.available()) {
    char c = gpsSerial.read();
    gps.encode(c);
  }
  if (gps.location.isUpdated()) {
    lat = gps.location.lat();
    lon = gps.location.lng();
  }
}

void sendTrackingPing() {
  if (TRACKING_INTERVAL_SEC <= 0 || strlen(TRACK_URL) == 0) return;
  if (lat == 0.0 && lon == 0.0) return;
  unsigned long now = millis();
  if (lastTrackAttemptMs != 0 && (now - lastTrackAttemptMs) < 1500UL) return;

  unsigned long elapsedSucc =
      (lastTrackSuccessMs == 0) ? (unsigned long)TRACKING_INTERVAL_SEC * 1000UL + 1UL : (now - lastTrackSuccessMs);
  double dist = 0.0;
  if (hasSentTrack) {
    dist = haversineM(lat, lon, lastSentLat, lastSentLon);
  }
  bool shouldPeriodic = elapsedSucc >= (unsigned long)TRACKING_INTERVAL_SEC * 1000UL;
  bool shouldMove = hasSentTrack && dist >= (double)TRACKING_MOVE_METERS
                    && elapsedSucc >= (unsigned long)TRACKING_MIN_INTERVAL_SEC * 1000UL;
  if (!shouldPeriodic && !shouldMove) return;

  lastTrackAttemptMs = now;
  String body = "{\"device_id\":\"";
  body += DEVICE_ID;
  body += "\",\"latitude\":";
  body += String(lat, 6);
  body += ",\"longitude\":";
  body += String(lon, 6);
  body += "}";

  if (httpPost(TRACK_URL, body)) {
    lastTrackSuccessMs = now;
    lastSentLat = lat;
    lastSentLon = lon;
    hasSentTrack = true;
  }
}

void alertFeedback() {
  ledBlink(5, 150, 100);
}

void sendEmergency() {
  // Build LoRa payload: "device_id,lat,lon,alert_type"
  String payload = String(DEVICE_ID) + "," + String(lat, 6) + "," + String(lon, 6) + "," + String(ALERT_TYPE);

  // --- Primary: LoRa ---
  bool loraOk = false;
  LoRa.beginPacket();
  LoRa.print(payload);
  loraOk = LoRa.endPacket();

  if (loraOk) {
    Serial.print("LoRa sent: ");
    Serial.println(payload);
  } else {
    Serial.println("LoRa send failed");
  }

  // --- Fallback: WiFi direct to Flask ---
  if (!loraOk && strlen(FLASK_URL) > 0) {
    Serial.println("Trying WiFi fallback to Flask...");
    String body = "{\"device_id\":\"";
    body += DEVICE_ID;
    body += "\",\"latitude\":";
    body += String(lat, 6);
    body += ",\"longitude\":";
    body += String(lon, 6);
    body += ",\"alert_type\":\"";
    body += ALERT_TYPE;
    body += "\"}";

    if (httpPost(FLASK_URL, body)) {
      Serial.println("Alert delivered via WiFi fallback");
    } else {
      Serial.println("WiFi fallback also failed");
    }
  }

  alertFeedback();
  sentThisPress = true;
}

void setup() {
  Serial.begin(115200);
  while (!Serial) delay(10);
  Serial.println("\n=== Patrol Monitoring System - SENDER ===");

  // LED
  pinMode(LED_PIN, OUTPUT);
  ledOff();

  // Button (internal pull-up; pressed = LOW)
  pinMode(BUTTON_PIN, INPUT_PULLUP);

  // GPS (UART2)
  gpsSerial.begin(9600, SERIAL_8N1, GPS_RX_PIN, GPS_TX_PIN);
  Serial.println("GPS UART started (9600 baud)");

  // LoRa
  LoRa.setPins(LORA_SS_PIN, LORA_RST_PIN, LORA_DIO0_PIN);
  if (!LoRa.begin(LORA_FREQ_HZ)) {
    Serial.println("ERROR: LoRa init failed! Check wiring.");
    while (1) {
      ledBlink(1, 100, 100);
    }
  }
  LoRa.setSyncWord(LORA_SYNC_WORD);
  LoRa.setSpreadingFactor(LORA_SF);
  LoRa.setSignalBandwidth(LORA_BW);
  LoRa.setCodingRate4(LORA_CODING_RATE);
  LoRa.setTxPower(LORA_TX_POWER);
  Serial.printf("LoRa OK: %.0f MHz, SF%d, BW%.0f kHz, CR4/%d, TX %d dBm\n",
                LORA_FREQ_HZ / 1E6, LORA_SF, LORA_BW / 1E3, LORA_CODING_RATE, LORA_TX_POWER);

  // WiFi status
  if (strlen(FLASK_URL) > 0) {
    Serial.printf("WiFi fallback: ON -> %s\n", FLASK_URL);
  } else {
    Serial.println("WiFi fallback: OFF");
  }
  if (TRACKING_INTERVAL_SEC > 0 && strlen(TRACK_URL) > 0) {
    Serial.printf("Live tracking: ON (<= %d sec, or after ~%dm move / %ds) -> %s\n",
                  TRACKING_INTERVAL_SEC, TRACKING_MOVE_METERS, TRACKING_MIN_INTERVAL_SEC, TRACK_URL);
  } else {
    Serial.println("Live tracking: OFF");
  }

  Serial.println("Hold button 2-3 sec to send emergency.");
  ledBlink(3, 200, 200);
  Serial.println("--- All system components running ---");
}

void loop() {
  // Read GPS
  readGPS();

  // Live tracking ping
  sendTrackingPing();

  // Button logic (active LOW with pull-up)
  bool buttonDown = (digitalRead(BUTTON_PIN) == LOW);

  if (buttonDown) {
    if (!buttonWasDown) {
      buttonPressedAt = millis();
      sentThisPress = false;
    }
    buttonWasDown = true;

    if ((millis() - buttonPressedAt) >= LONG_PRESS_MS && !sentThisPress) {
      Serial.printf("\n>>> EMERGENCY TRIGGERED! Lat=%.6f Lon=%.6f <<<\n", lat, lon);
      sendEmergency();
    }
  } else {
    buttonWasDown = false;
  }

  delay(20);
}
