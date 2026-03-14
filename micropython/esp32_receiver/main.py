# ESP32 RECEIVER (Board 1) - LoRa gateway only. Do NOT use sender/patrol_device here.
# Upload to RECEIVER board: config.py, main.py, lora_sx127x.py, lora_gateway.py
# (patrol_device.py is for the SENDER board only)

import lora_gateway
lora_gateway.run()
