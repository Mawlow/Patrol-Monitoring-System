# ESP32 Sender (Board 2) - LoRa + GPS + GSM + button
# Edit pins/phone if needed, then run main.py in Thonny.

# LoRa (must match receiver). DIO0 on GPIO 4 so GPIO 2 can be used for LED only.
LORA_FREQ_MHZ = 433
LORA_SYNC_WORD = 0x12
LORA_SS_PIN = 5
LORA_RST_PIN = 14
LORA_DIO0_PIN = 4   # LoRa DIO0 (GPIO 2 reserved for built-in LED)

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

# SIM800L SMS (optional): set admin phone to enable SMS alert
ADMIN_PHONE = None  # e.g. "+639171234567" or None to disable
SIM800L_TX_PIN = 25
SIM800L_RX_PIN = 26
