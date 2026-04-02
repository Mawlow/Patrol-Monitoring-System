# ESP32 Sender (Board 2) - LoRa + GPS + GSM + button
# Edit pins/phone if needed, then run main.py in Thonny.

# LoRa (must match receiver). DIO0 on GPIO 4 so GPIO 2 can be used for LED only.
LORA_FREQ_MHZ = 433
LORA_SYNC_WORD = 0x12
LORA_SS_PIN = 5
LORA_RST_PIN = 14
LORA_DIO0_PIN = 4   # LoRa DIO0 (GPIO 2 reserved for built-in LED)
# Longer range: higher SF = more range/slower. TX power in dBm (check local limits; 14 or 17 typical).
LORA_SF = 10           # Spreading factor 7–12 (10 = good balance, 12 = max range)
LORA_BW_KHZ = 125      # Bandwidth kHz (125 = standard long range)
LORA_CODING_RATE = 8   # 5,6,7,8 for 4/5–4/8 (8 = more robust)
LORA_TX_POWER_DBM = 17 # TX power dBm (2–17; use 14 if 17 not allowed in your region)

# Device (set per unit; used in every alert from this board)
DEVICE_ID = "patrol_01"
ALERT_TYPE = "patrol_emergency"
LONG_PRESS_MS = 2500

# GPS UART (NEO-6M: TX->ESP32 RX, RX->ESP32 TX)
GPS_TX_PIN = 17
GPS_RX_PIN = 16

# Button and feedback
BUTTON_PIN = 15   # Do not use GPIO 0 (boot button); use a free GPIO e.g. 15
# LED: GPIO 2 = built-in LED (no conflict; LoRa DIO0 is on GPIO 4). Or use another free GPIO for external LED.
LED_PIN = 2
LED_ACTIVE_LOW = True   # True for built-in (GPIO 2); False for external LED
BUZZER_PIN = None   # Set to GPIO number (e.g. 13) for buzzer, else None

# WiFi: used for alert fallback and live GPS tracking.
WIFI_SSID = "ZTE_2.4G_2hDpYx"
WIFI_PASS = "dniZYDVK"
FLASK_URL = "http://192.168.1.100:5000/api/emergency"  # Change IP to your Flask server's LAN IP, or None to disable

# Optional: full URL for live tracking (same host/port as Flask). If None, derived from FLASK_URL -> .../api/track
TRACK_URL = None  # e.g. "http://192.168.1.100:5000/api/track"

# Live tracking: sender sends GPS position to Flask over WiFi so the dashboard shows real-time movement.
# Updates happen at least every TRACKING_INTERVAL_SEC when stationary, and sooner when the device moves.
TRACKING_INTERVAL_SEC = 8  # Max seconds between pings when not moving much. Set 0 to disable tracking.
TRACKING_MIN_INTERVAL_SEC = 3  # Minimum seconds between pings when location changed by TRACKING_MOVE_METERS.
TRACKING_MOVE_METERS = 18  # If GPS moves at least this far from last sent point, send again (after min interval).

# SIM800L SMS (optional): set admin phone to enable SMS alert
ADMIN_PHONE = None  # e.g. "+639171234567" or None to disable
SIM800L_TX_PIN = 25
SIM800L_RX_PIN = 26
