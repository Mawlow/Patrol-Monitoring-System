/*
 * Patrol Monitoring System - ESP32 RECEIVER / LoRa Gateway (Arduino IDE)
 *
 * Hardware: ESP32 DevKit + LoRa SX1278 (433 MHz) + WiFi
 *
 * Logic:
 *   - Connects to WiFi and prints its IP address
 *   - Listens for LoRa packets from the sender ("device_id,lat,lon,alert_type")
 *   - Buffers received alerts in memory (with duplicate detection)
 *   - Runs an HTTP server on port 8080 serving GET /api/alerts as JSON
 *   - Flask web app polls this endpoint to get alerts and show them on the dashboard
 *
 * Arduino IDE setup:
 *   Board: "ESP32 Dev Module"
 *   Libraries needed (install via Library Manager):
 *     - LoRa by Sandeep Mistry (search "LoRa")
 *     - ArduinoJson by Benoit Blanchon (search "ArduinoJson")
 *     - WiFi (built-in with ESP32 board package)
 *
 * Wiring:
 *   LoRa SX1278:  NSS=5, RST=15, DIO0=4, SCK=18, MISO=19, MOSI=22
 *   (Receiver uses RST=15, MOSI=22 to keep all pins on right side of DevKit.
 *    Sender uses RST=14, MOSI=23. Both use same radio settings.)
 */

#include <SPI.h>
#include <LoRa.h>
#include <WiFi.h>
#include <ArduinoJson.h>

// ========================== CONFIGURATION ==========================

// LoRa pins (receiver wiring — must match your board)
#define LORA_SS_PIN     5
#define LORA_RST_PIN    15    // Receiver uses GPIO 15 (sender uses 14)
#define LORA_DIO0_PIN   4
#define LORA_SCK_PIN    18
#define LORA_MISO_PIN   19
#define LORA_MOSI_PIN   22    // Receiver uses GPIO 22 (sender uses 23)

// LoRa radio config (MUST match sender exactly)
#define LORA_FREQ_HZ    433E6
#define LORA_SYNC_WORD  0x12
#define LORA_SF         10
#define LORA_BW         125E3
#define LORA_CODING_RATE 8

// WiFi
const char* WIFI_SSID = "ZTE_2.4G_2hDpYx";
const char* WIFI_PASS = "dniZYDVK";

// HTTP server port (Flask polls http://RECEIVER_IP:8080/api/alerts)
#define HTTP_SERVER_PORT 8080

// Max alerts in buffer
#define ALERTS_BUFFER_MAX 50

// ======================== END CONFIGURATION ========================

WiFiServer server(HTTP_SERVER_PORT);

struct Alert {
  String device_id;
  double latitude;
  double longitude;
  String alert_type;
};

Alert alertsBuffer[ALERTS_BUFFER_MAX];
int alertsCount = 0;

// Last alert for dedup
String lastDeviceId = "";
double lastLat = 0.0;
double lastLon = 0.0;

void connectWiFi() {
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  Serial.print("Connecting to WiFi");
  int tries = 0;
  while (WiFi.status() != WL_CONNECTED && tries < 60) {
    delay(500);
    Serial.print(".");
    tries++;
  }
  Serial.println();
  if (WiFi.status() == WL_CONNECTED) {
    Serial.println();
    Serial.println("========================================");
    Serial.print(">>> RECEIVER IP: ");
    Serial.print(WiFi.localIP());
    Serial.println(" <<<");
    Serial.println("    Put this IP in the Flask server Settings to connect.");
    Serial.println("========================================");
    Serial.println();
  } else {
    Serial.println("ERROR: WiFi failed! Check SSID and password.");
  }
}

bool isDuplicate(const String& devId, double la, double lo) {
  if (devId == lastDeviceId) {
    // Same device, same location rounded to 5 decimals
    long rla1 = (long)(la * 100000);
    long rlo1 = (long)(lo * 100000);
    long rla2 = (long)(lastLat * 100000);
    long rlo2 = (long)(lastLon * 100000);
    if (rla1 == rla2 && rlo1 == rlo2) return true;
  }
  return false;
}

void appendAlert(const String& devId, double la, double lo, const String& alertType) {
  if (isDuplicate(devId, la, lo)) {
    Serial.println("Duplicate alert skipped");
    return;
  }
  lastDeviceId = devId;
  lastLat = la;
  lastLon = lo;

  if (alertsCount >= ALERTS_BUFFER_MAX) {
    // Shift buffer: remove oldest
    for (int i = 0; i < ALERTS_BUFFER_MAX - 1; i++) {
      alertsBuffer[i] = alertsBuffer[i + 1];
    }
    alertsCount = ALERTS_BUFFER_MAX - 1;
  }
  alertsBuffer[alertsCount].device_id = devId;
  alertsBuffer[alertsCount].latitude = la;
  alertsBuffer[alertsCount].longitude = lo;
  alertsBuffer[alertsCount].alert_type = alertType.length() > 0 ? alertType : "patrol_emergency";
  alertsCount++;
}

void processPayload(const String& payload) {
  Serial.print("LoRa raw: ");
  Serial.println(payload);

  // Expected format: "device_id,lat,lon,alert_type"
  int c1 = payload.indexOf(',');
  if (c1 < 0) { Serial.println("Bad payload (no commas)"); return; }
  int c2 = payload.indexOf(',', c1 + 1);
  if (c2 < 0) { Serial.println("Bad payload (need 3 commas)"); return; }
  int c3 = payload.indexOf(',', c2 + 1);

  String devId = payload.substring(0, c1);
  String sLat  = payload.substring(c1 + 1, c2);
  String sLon  = (c3 >= 0) ? payload.substring(c2 + 1, c3) : payload.substring(c2 + 1);
  String aType = (c3 >= 0) ? payload.substring(c3 + 1) : "patrol_emergency";

  devId.trim();
  sLat.trim();
  sLon.trim();
  aType.trim();

  double la = sLat.toDouble();
  double lo = sLon.toDouble();

  if (la == 0.0 && lo == 0.0) { Serial.println("Bad payload (zero coords)"); return; }
  if (la < -90 || la > 90 || lo < -180 || lo > 180) { Serial.println("Bad payload (coords out of range)"); return; }

  Serial.printf("LoRa received: %s %.6f, %.6f %s\n", devId.c_str(), la, lo, aType.c_str());
  appendAlert(devId, la, lo, aType);
}

void handleHTTPClient(WiFiClient& client) {
  unsigned long start = millis();
  while (client.connected() && !client.available() && (millis() - start) < 2000) {
    delay(1);
  }
  if (!client.available()) { client.stop(); return; }

  String request = client.readStringUntil('\n');

  if (request.indexOf("GET /api/alerts") >= 0) {
    // Build JSON response
    JsonDocument doc;
    JsonArray arr = doc["alerts"].to<JsonArray>();
    for (int i = 0; i < alertsCount; i++) {
      JsonObject obj = arr.add<JsonObject>();
      obj["device_id"]  = alertsBuffer[i].device_id;
      obj["latitude"]   = alertsBuffer[i].latitude;
      obj["longitude"]  = alertsBuffer[i].longitude;
      obj["alert_type"] = alertsBuffer[i].alert_type;
    }

    String body;
    serializeJson(doc, body);

    client.println("HTTP/1.0 200 OK");
    client.println("Content-Type: application/json");
    client.println("Access-Control-Allow-Origin: *");
    client.print("Content-Length: ");
    client.println(body.length());
    client.println();
    client.print(body);
  } else {
    client.println("HTTP/1.0 404 Not Found");
    client.println("Content-Length: 0");
    client.println();
  }

  delay(1);
  client.stop();
}

void setup() {
  Serial.begin(115200);
  while (!Serial) delay(10);
  Serial.println("\n=== Patrol Monitoring System - RECEIVER / LoRa Gateway ===");

  // LoRa — use custom SPI pins for receiver board
  SPI.begin(LORA_SCK_PIN, LORA_MISO_PIN, LORA_MOSI_PIN, LORA_SS_PIN);
  LoRa.setPins(LORA_SS_PIN, LORA_RST_PIN, LORA_DIO0_PIN);

  if (!LoRa.begin(LORA_FREQ_HZ)) {
    Serial.println("ERROR: LoRa init failed! Check wiring.");
    while (1) delay(1000);
  }
  LoRa.setSyncWord(LORA_SYNC_WORD);
  LoRa.setSpreadingFactor(LORA_SF);
  LoRa.setSignalBandwidth(LORA_BW);
  LoRa.setCodingRate4(LORA_CODING_RATE);
  Serial.printf("LoRa OK: %.0f MHz, SF%d, BW%.0f kHz, CR4/%d\n",
                LORA_FREQ_HZ / 1E6, LORA_SF, LORA_BW / 1E3, LORA_CODING_RATE);

  // WiFi
  connectWiFi();

  // HTTP server
  server.begin();
  Serial.printf("HTTP server on port %d — Flask polls GET /api/alerts\n", HTTP_SERVER_PORT);
  Serial.println("--- All system components running ---");
}

void loop() {
  // Check for LoRa packet
  int packetSize = LoRa.parsePacket();
  if (packetSize > 0) {
    String incoming = "";
    while (LoRa.available()) {
      incoming += (char)LoRa.read();
    }
    if (incoming.length() > 0) {
      processPayload(incoming);
    }
  }

  // Handle HTTP clients (Flask polling)
  WiFiClient client = server.available();
  if (client) {
    handleHTTPClient(client);
  }

  delay(10);
}
