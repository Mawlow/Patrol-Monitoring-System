================================================================================
  PATROL MONITORING SYSTEM - HARDWARE CODE (one sketch, LoRa included)
================================================================================

Single file:  patrol_monitoring/patrol_monitoring.ino

Two modes in one code (choose at top of file):
  1. MODE_PATROL_DEVICE  - Officer unit: GPS + LoRa + button
  2. MODE_LORA_GATEWAY   - Gateway: LoRa RX + WiFi, POSTs to server

--------------------------------------------------------------------------------
How to use
--------------------------------------------------------------------------------
  - Open the .ino in Arduino IDE.
  - For the OFFICER DEVICE: leave  #define MODE_PATROL_DEVICE  and comment out
    MODE_LORA_GATEWAY. Upload to the patrol unit (ESP32 + GPS + LoRa + button).
  - For the GATEWAY: comment out MODE_PATROL_DEVICE and uncomment
    #define MODE_LORA_GATEWAY. Edit WIFI_SSID, WIFI_PASS, SERVER_URL. Upload
    to the gateway unit (ESP32 + LoRa, connected to WiFi).

--------------------------------------------------------------------------------
Libraries (Sketch -> Include Library -> Manage Libraries)
--------------------------------------------------------------------------------
  - TinyGPS++ by Mikal Hart
  - ArduinoJson by Benoit Blanchon
  - LoRa by Sandeep Mistry

--------------------------------------------------------------------------------
System components (all in this one code)
--------------------------------------------------------------------------------
  PATROL DEVICE:
    - ESP32, GPS (NEO-6M), LoRa (SX1278), emergency button, LED
    - Flow: Button 2-3 sec -> read GPS -> send over LoRa

  LORA GATEWAY:
    - ESP32, LoRa (SX1278), WiFi
    - Flow: Receive LoRa packet -> parse -> HTTP POST to Flask server

--------------------------------------------------------------------------------
Wiring - Patrol device
--------------------------------------------------------------------------------
  GPS NEO-6M:
    TX  -> GPIO 16 (ESP32 RX2)
    RX  -> GPIO 17 (ESP32 TX2)
    VCC -> 3.3V, GND -> GND

  LoRa (SX1276/77/78) - typical ESP32:
    NSS  -> GPIO 5, RST -> GPIO 14, DIO0 -> GPIO 2
    SCK  -> GPIO 18, MISO -> GPIO 19, MOSI -> GPIO 23
    VCC 3.3V, GND GND

  Button: one leg -> GPIO 0, other -> GND

--------------------------------------------------------------------------------
Wiring - Gateway
--------------------------------------------------------------------------------
  Same LoRa pins as above. No GPS or button.

--------------------------------------------------------------------------------
Config (edit in .ino)
--------------------------------------------------------------------------------
  Both: LORA_BAND (433E6 or 868E6), LORA_SYNC_WORD (same on both)
  Patrol device: DEVICE_ID, LONG_PRESS_MS
  Gateway: WIFI_SSID, WIFI_PASS, SERVER_URL

================================================================================
