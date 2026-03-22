# Patrol Monitoring System – MicroPython (Thonny IDE)

**Full stack setup (PC + WiFi + dashboard Settings):** see **[../SETUP.md](../SETUP.md)** in the repo root.

The code is **split into two separate projects**, one per ESP32. There is no shared codebase and no MODE switch.

| Board | Folder | What it does |
|-------|--------|----------------|
| **ESP32 #1 – Receiver** | **[esp32_receiver/](esp32_receiver/)** | ESP32 + LoRa only. Receives LoRa packets and POSTs to the web server via WiFi. |
| **ESP32 #2 – Patrol device** | **[esp32_sender/](esp32_sender/)** | ESP32 + LoRa + GPS + GSM SIM800L + button. Sends emergency over LoRa and optional SMS. |

**Flow:** Patrol device (button) → LoRa → Receiver → WiFi → Web server → Dashboard.

---

## Prerequisites

- **ESP32** with MicroPython firmware
- **Thonny IDE** ([thonny.org](https://thonny.org))
- Hardware: see **WIRING.md** in the project root

---

## Board 1: Receiver

1. Open the **`esp32_receiver`** folder in Thonny.
2. Edit **`config.py`**: set `WIFI_SSID`, `WIFI_PASS`, `SERVER_URL`.
3. Upload to the ESP32: **config.py**, **main.py**, **lora_sx127x.py**, **lora_gateway.py**.
4. Run **main.py**.

See **[esp32_receiver/README.md](esp32_receiver/README.md)** for details.

---

## Board 2: Patrol device (sender)

1. Open the **`esp32_sender`** folder in Thonny.
2. Edit **`config.py`** if needed (pins, `ADMIN_PHONE` for SMS).
3. Upload to the ESP32: **config.py**, **main.py**, **lora_sx127x.py**, **gps_parse.py**, **patrol_device.py**, **sim800l_sms.py**.
4. Run **main.py**. Hold the button 2–3 seconds to send an emergency.

See **[esp32_sender/README.md](esp32_sender/README.md)** for details.

---

## Testing wiring (CLI)

- **Sender:** In **esp32_sender/** open **test_components.py**, upload it with **config.py** and **lora_sx127x.py**, then Run. Output in Thonny shell.
- **Receiver:** In **esp32_receiver/** open **test_gateway.py**, upload with **config.py** and **lora_sx127x.py**, then Run.

See **[TESTING.md](TESTING.md)** for full steps and troubleshooting.

---

## Wiring

Wiring is described in the project **[WIRING.md](../WIRING.md)** (receiver vs patrol device pins and connections).
