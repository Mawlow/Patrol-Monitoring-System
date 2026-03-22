# ESP32 Receiver (Board 1) - LoRa + WiFi only
# Flask connects TO this receiver (using RECEIVER_IP). Receiver serves alerts on HTTP.

# LoRa – right-side-only option: all pins on the right column of ESP32 DevKit (cleaner wiring).
# Sender can keep NSS=5, RST=14, DIO0=4, SCK=18, MISO=19, MOSI=23; only receiver uses this mapping.
# Must match sender: same SF, BW, coding rate.
LORA_FREQ_MHZ = 433
LORA_SYNC_WORD = 0x12
LORA_SS_PIN = 5
LORA_RST_PIN = 15   # Right side (sender uses 14)
LORA_DIO0_PIN = 4
LORA_SCK_PIN = 18
LORA_MISO_PIN = 19
LORA_MOSI_PIN = 22   # Right side (sender uses 23)
LORA_SF = 10
LORA_BW_KHZ = 125
LORA_CODING_RATE = 8

# WiFi (receiver gets an IP from router; put that IP in Flask as RECEIVER_IP)
WIFI_SSID = "ZTE_2.4G_2hDpYx"
WIFI_PASS = "dniZYDVK"

# HTTP server on receiver: Flask will poll http://RECEIVER_IP:8080/api/alerts
HTTP_SERVER_PORT = 8080
# Optional: also POST to a server (set to None to disable). If set, receiver both serves GET and POSTs here.
SERVER_URL = None   # e.g. "http://192.168.1.100:5000/api/emergency" or None
