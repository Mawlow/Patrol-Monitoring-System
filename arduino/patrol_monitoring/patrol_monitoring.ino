#define MODE_PATROL_DEVICE 
#include <SPI.h>
#include <LoRa.h>
#include <ArduinoJson.h>

#if defined(MODE_PATROL_DEVICE)
  #include <TinyGPS++.h>
  #include <HardwareSerial.h>
  HardwareSerial gpsSerial(2);
  TinyGPSPlus gps;
  #define GPS_RX   16
  #define GPS_TX   17
  #define BUTTON_PIN 0
  unsigned long buttonPressedAt = 0;
  bool buttonWasDown = false;
  bool sentThisPress = false;
#endif

#if defined(MODE_LORA_GATEWAY)
  #include <WiFi.h>
  #include <HTTPClient.h>
#endif

// ============ CONFIG - EDIT THESE ============
#define LORA_BAND         433E6       // 433 MHz (use 868E6 for EU)
#define LORA_SYNC_WORD    0x12        // Must match on device and gateway
#define LORA_SS           5
#define LORA_RST          14
#define LORA_DIO0         2

#if defined(MODE_PATROL_DEVICE)
  #define DEVICE_ID       "patrol_01"
  #define ALERT_TYPE      "patrol_emergency"
  #define LONG_PRESS_MS   2500
#endif

#if defined(MODE_LORA_GATEWAY)
  #define WIFI_SSID       "YOUR_WIFI_SSID"
  #define WIFI_PASS       "YOUR_WIFI_PASSWORD"
  #define SERVER_URL      "http://YOUR_SERVER_IP:5000/api/emergency"
#endif
// =============================================

void setup() {
  Serial.begin(115200);

#if defined(MODE_PATROL_DEVICE)
  gpsSerial.begin(9600, SERIAL_8N1, GPS_RX, GPS_TX);
  pinMode(BUTTON_PIN, INPUT_PULLUP);
  pinMode(LED_BUILTIN, OUTPUT);
  digitalWrite(LED_BUILTIN, LOW);

  LoRa.setPins(LORA_SS, LORA_RST, LORA_DIO0);
  if (!LoRa.begin(LORA_BAND)) {
    Serial.println("LoRa init failed. Check wiring.");
    while (1) { delay(1000); }
  }
  LoRa.setSyncWord(LORA_SYNC_WORD);
  Serial.println("Mode: PATROL DEVICE (GPS + LoRa + Button)");
  Serial.println("GPS: reading. Button: GPIO 0. Hold 2-3 sec to send over LoRa.");
  Serial.println("--- All system components running ---");
#endif

#if defined(MODE_LORA_GATEWAY)
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  Serial.print("WiFi connecting");
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }
  Serial.println("\nWiFi OK.");

  LoRa.setPins(LORA_SS, LORA_RST, LORA_DIO0);
  if (!LoRa.begin(LORA_BAND)) {
    Serial.println("LoRa init failed.");
    while (1) delay(1000);
  }
  LoRa.setSyncWord(LORA_SYNC_WORD);
  Serial.println("Mode: LORA GATEWAY. Listening for packets, will POST to server.");
  Serial.println("--- All system components running ---");
#endif
}

void loop() {
#if defined(MODE_PATROL_DEVICE)
  while (gpsSerial.available() > 0)
    gps.encode(gpsSerial.read());

  bool buttonDown = (digitalRead(BUTTON_PIN) == LOW);
  if (buttonDown) {
    if (!buttonWasDown) {
      buttonPressedAt = millis();
      sentThisPress = false;
    }
    buttonWasDown = true;
    if (millis() - buttonPressedAt >= LONG_PRESS_MS && !sentThisPress) {
      sendEmergencyOverLoRa();
      sentThisPress = true;
      digitalWrite(LED_BUILTIN, HIGH);
      delay(500);
      digitalWrite(LED_BUILTIN, LOW);
    }
  } else {
    buttonWasDown = false;
  }
  delay(20);
#endif

#if defined(MODE_LORA_GATEWAY)
  int packetSize = LoRa.parsePacket();
  if (packetSize > 0) {
    String payload = "";
    while (LoRa.available())
      payload += (char)LoRa.read();
    processReceivedPacket(payload);
  }
  delay(10);
#endif
}

#if defined(MODE_PATROL_DEVICE)
void sendEmergencyOverLoRa() {
  double lat = gps.location.isValid() ? gps.location.lat() : 0.0;
  double lon = gps.location.isValid() ? gps.location.lng() : 0.0;
  String payload = String(DEVICE_ID) + "," + String(lat, 6) + "," + String(lon, 6) + "," + String(ALERT_TYPE);

  LoRa.beginPacket();
  LoRa.print(payload);
  LoRa.endPacket();
  Serial.println("LoRa sent: " + payload);
}
#endif

#if defined(MODE_LORA_GATEWAY)
void processReceivedPacket(String payload) {
  Serial.println("LoRa received: " + payload);
  int c1 = payload.indexOf(',');
  int c2 = payload.indexOf(',', c1 + 1);
  int c3 = payload.indexOf(',', c2 + 1);
  if (c1 <= 0 || c2 <= c1 || c3 <= c2) {
    Serial.println("Bad payload.");
    return;
  }
  String deviceId  = payload.substring(0, c1);
  String latStr    = payload.substring(c1 + 1, c2);
  String lonStr    = payload.substring(c2 + 1, c3);
  String alertType = payload.substring(c3 + 1);
  alertType.trim();
  if (alertType.length() == 0) alertType = "patrol_emergency";

  StaticJsonDocument<256> doc;
  doc["device_id"]  = deviceId;
  doc["latitude"]  = latStr.toDouble();
  doc["longitude"] = lonStr.toDouble();
  doc["alert_type"] = alertType;
  String body;
  serializeJson(doc, body);

  HTTPClient http;
  http.begin(SERVER_URL);
  http.addHeader("Content-Type", "application/json");
  int code = http.POST(body);
  String res = http.getString();
  http.end();
  Serial.print("POST ");
  Serial.print(code);
  Serial.println(" " + res);
}
#endif
