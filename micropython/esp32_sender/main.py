# ESP32 Sender - run this in Thonny on Board 2 (LoRa + GPS + GSM + button)
# Upload: config.py, main.py, lora_sx127x.py, gps_parse.py, patrol_device.py, sim800l_sms.py

import patrol_device
patrol_device.run()
