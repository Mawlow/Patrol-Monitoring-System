# ESP32 Sender (Board 2)

**Hardware:** ESP32 + LoRa SX127x + GPS NEO-6M + optional SIM800L + emergency button.

## Thonny

1. Open folder `esp32_sender` in Thonny (or open the files from this folder).
2. Edit `config.py` if needed: pins, `ADMIN_PHONE` for SMS (or `None` to disable).
3. Upload to the ESP32: `config.py`, `main.py`, `lora_sx127x.py`, `gps_parse.py`, `patrol_device.py`, `sim800l_sms.py`.
4. Run `main.py`.
5. Hold the button 2–3 seconds to send an emergency over LoRa (and optional SMS).

**Console sensor test:** Run **`test_sensors.py`** (with `config.py`, `lora_sx127x.py`, `gps_parse.py` on the device) for a continuous readout of GPS, button, LoRa status. When you hold the button 2–3 s it prints `EMERGENCY TRIGGERED!` and blinks LED/beeps buzzer (no LoRa send in test). Same pins as main.

No MODE switch—this folder is sender-only.
