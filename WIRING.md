# Patrol Monitoring System – ESP32 Wiring Guide

This document describes how to connect **every hardware component** to the **ESP32 DevKit**. The system uses **two ESP32 boards**: one **receiver** and one **patrol (officer) device**.

---

## Two-ESP32 setup (overview)

| Board | Contains | Role |
|-------|----------|------|
| **ESP32 #1 – Receiver** | ESP32 + **LoRa** | Receives LoRa packets from the patrol device, connects to WiFi, and POSTs alerts to the web server. **No GPS, no GSM, no button.** |
| **ESP32 #2 – Patrol device** | ESP32 + **LoRa** + **GSM SIM800L** + **GPS** + **button** (+ optional LED/buzzer) | Officer unit. When the button is pressed: sends alert over **LoRa** to the receiver and sends **SMS** to admin via **SIM800L**. |

**Data flow:**  
Patrol device (button press) → LoRa → **Receiver** (ESP32+LoRa) → WiFi → Web server → Dashboard.  
SMS is sent **from the patrol device only** (SIM800L), not from the receiver or server.

- **Receiver wiring** (sections 1 + 3 only): ESP32 + LoRa + power.
- **Patrol device wiring** (sections 1–7): ESP32 + LoRa + SIM800L + GPS + button + LED/buzzer.

**Code (Thonny/MicroPython):** Use **`micropython/esp32_receiver/`** for the receiver and **`micropython/esp32_sender/`** for the patrol device. Each folder is separate; open it in Thonny, edit its `config.py`, upload the listed files, and run `main.py`. See [micropython/README.md](micropython/README.md).

---

## Quick reference: ESP32 → components (patrol device)

| Component           | Connection to ESP32                    | Notes                    |
|---------------------|----------------------------------------|--------------------------|
| **GPS NEO-6M**      | UART2 (TX→16, RX→17)                   | 3.3 V, GND               |
| **LoRa SX1278**     | SPI (NSS=5, RST=14, DIO0=4, SCK/MISO/MOSI) | 3.3 V, GND. DIO0 on 4 so GPIO 2 = LED |
| **GSM SIM800L**     | UART1 (TX→25, RX→26)                    | 3.7–4.2 V, GND           |
| **Emergency button**| GPIO 15 ↔ GND (internal pull-up)       | Momentary push; avoid GPIO 0 (boot)   |
| **LED (visual)**    | GPIO 2 (built-in); or another free GPIO for external LED | Default: GPIO 2, LED_ACTIVE_LOW=True. GPIO 4 = LoRa DIO0. |
| **Buzzer (audio)**  | GPIO 13 → Buzzer+ / Buzzer- → GND | Optional (GPIO 4 = LoRa DIO0) |

---

## 1. ESP32 DevKit pinout (reference)

- **3.3 V** – Use for GPS and LoRa (do not use for SIM800L).
- **GND** – Common ground for all modules.
- **GPIO 0** – Boot button on many boards; avoid for user circuits.
- **GPIO 2** – **Built-in LED only** (LED_PIN=2, LED_ACTIVE_LOW=True). No LoRa on this pin.
- **GPIO 4** – **LoRa DIO0** (interrupt/polling). Wire LoRa DIO0 to GPIO 4.
- **GPIO 15** – Emergency button (recommended; internal pull-up).
- **GPIO 5, 14, 4** – LoRa NSS, RST, DIO0.
- **GPIO 16, 17** – UART2 RX, TX (GPS).
- **GPIO 18, 19, 23** – SPI SCK, MISO, MOSI (LoRa).
- **GPIO 25, 26** – UART1 TX, RX (SIM800L).

---

## 2. GPS NEO-6M → ESP32

| GPS NEO-6M pin | Connect to ESP32 | Notes              |
|----------------|------------------|--------------------|
| **VCC**        | **3.3 V**        | 3.3 V only         |
| **GND**        | **GND**          |                    |
| **TX**         | **GPIO 16 (RX2)**| GPS sends → ESP32 receives |
| **RX**         | **GPIO 17 (TX2)**| ESP32 sends → GPS receives (can leave unconnected if not sending) |

- Use **UART2** on the ESP32 (TX=17, RX=16).
- Baud rate: **9600**.
- GPS **TX** must go to ESP32 **RX** (GPIO 16).

---

## 3. LoRa SX1278 (or SX1276/77) → ESP32

| LoRa SX1278 pin | Connect to ESP32 | Notes    |
|-----------------|------------------|----------|
| **VCC**         | **3.3 V**        |          |
| **GND**         | **GND**          |          |
| **NSS (CS)**    | **GPIO 5**       | Chip select |
| **RST**         | **GPIO 14**      | Reset    |
| **DIO0**        | **GPIO 4**       | Interrupt (optional for polling); GPIO 2 kept for LED |
| **SCK**         | **GPIO 18**      | SPI clock |
| **MISO**        | **GPIO 19**      | SPI MISO |
| **MOSI**        | **GPIO 23**      | SPI MOSI |

- Standard **SPI** on ESP32: SCK=18, MISO=19, MOSI=23.
- NSS, RST, DIO0 are configurable in code (match `config.py` or `.ino`).

---

## 4. GSM SIM800L → ESP32

| SIM800L pin | Connect to ESP32     | Notes                    |
|-------------|----------------------|--------------------------|
| **VCC**     | **3.7 V – 4.2 V**    | Use battery or regulator (not 3.3 V for reliable operation) |
| **GND**     | **GND**              |                          |
| **TX**      | **GPIO 26 (RX1)**    | SIM800L sends → ESP32 receives |
| **RX**      | **GPIO 25 (TX1)**    | ESP32 sends → SIM800L receives |

- Use **UART1**: ESP32 TX = GPIO 25 → SIM800L **RX**; ESP32 RX = GPIO 26 ← SIM800L **TX**.
- Baud rate: **9600**.
- **Power:** SIM800L needs 3.7–4.2 V and can draw high current on transmit. Use a separate 3.7 V Li-ion or a 4 V regulator; do not power from ESP32 3.3 V for the SIM800L.
- Insert **SIM card** and ensure antenna is connected.

---

## 5. Emergency button → ESP32

| Button terminal | Connect to ESP32 | Notes           |
|-----------------|------------------|-----------------|
| **Terminal 1**  | **GPIO 15**      |                 |
| **Terminal 2**  | **GND**          |                 |

- Use **internal pull-up** in code (INPUT_PULLUP). When the button is **not** pressed, GPIO reads HIGH; when **pressed**, it shorts to GND (LOW). Do not use GPIO 0 (boot button).
- Hold **2–3 seconds** to trigger emergency (handled in firmware).

---

## 6. LED (visual feedback) → ESP32

**Built-in LED (default):** **GPIO 2** only. Set in config: `LED_PIN = 2`, `LED_ACTIVE_LOW = True`. No wiring. (LoRa DIO0 is on GPIO 4, so no conflict.)

**External LED:** Use another free GPIO (e.g. 13). Wire: GPIO → 330 Ω → LED → GND. Set `LED_PIN = 13`, `LED_ACTIVE_LOW = False`. Do not use GPIO 4 (LoRa DIO0).

| LED / resistor   | Connect to ESP32 | Notes        |
|------------------|------------------|--------------|
| **GPIO 2**       | Built-in LED     | Default; LED_ACTIVE_LOW=True. GPIO 4 = LoRa DIO0 (not for LED). |
| **330 Ω resistor** | In series (external only) |              |

- If your external LED lights when the pin is **LOW**, set **`LED_ACTIVE_LOW = True`** in config.

---

## 7. Buzzer (audio alert) → ESP32

| Buzzer   | Connect to ESP32 | Notes                    |
|----------|------------------|--------------------------|
| **+ (red)**  | **GPIO 4**   | Or another free GPIO     |
| **− (black)**| **GND**      |                          |

- **Active buzzer:** connect as above; GPIO HIGH = beep.
- **Passive buzzer:** may need a transistor/driver; check datasheet. In config set `BUZZER_PIN = 4` (or the GPIO you use). Use `None` if no buzzer.

---

## 8. Power summary

| Component    | Supply voltage  | Source suggestion        |
|-------------|-----------------|---------------------------|
| **ESP32**   | 3.3 V or 5 V USB| USB or 3.3 V regulator    |
| **GPS NEO-6M** | 3.3 V        | ESP32 3.3 V pin           |
| **LoRa SX1278** | 3.3 V      | ESP32 3.3 V pin           |
| **SIM800L** | 3.7–4.2 V       | Li-ion battery or 4 V reg |
| **Button, LED, Buzzer** | 3.3 V logic | From ESP32          |

- Use a **common GND** for ESP32, GPS, LoRa, SIM800L, and peripherals.
- If SIM800L is powered from a separate battery, connect that battery’s **GND to ESP32 GND**.

---

## 9. Patrol device (ESP32 #2) – full wiring diagram

```
                    ESP32 DevKit (ESP32-WROOM-32)
                    ┌─────────────────────────────┐
                    │  3V3  GND  GPIO15 GPIO2 ... │
  GPS NEO-6M        │   │    │     │      │       │
  VCC ──────────────┼───┘    │     │      │       │
  GND ──────────────┼────────┘     │      │       │
  TX  ──────────────┼──────────────┼── RX2 (GPIO16)
  RX  ──────────────┼──────────────┼── TX2 (GPIO17)
                    │              │       │       │
  LoRa SX1278       │              │       │       │
  VCC ──────────────┼── 3V3        │       │       │
  GND ──────────────┼── GND       │       │       │
  NSS ──────────────┼── GPIO 5    │       │       │
  RST ──────────────┼── GPIO 14   │       │       │
  DIO0──────────────┼── GPIO 4
  SCK ──────────────┼── GPIO 18   │       │       │
  MISO──────────────┼── GPIO 19    │       │       │
  MOSI──────────────┼── GPIO 23    │       │       │
                    │              │       │       │
  SIM800L           │              │       │       │
  VCC ──────────────┼── 3.7–4.2 V (external)       │
  GND ──────────────┼── GND        │       │       │
  TX  ──────────────┼── GPIO 26 (RX1)     │       │
  RX  ──────────────┼── GPIO 25 (TX1)     │       │
                    │              │       │       │
  Button ────────────┼── GPIO 15 ───┘       │       │
  Button ───────────┼── GND                │       │
                    │                      │       │
  LED (built-in) ───┼── GPIO 2
  Buzzer + ─────────┼── GPIO 13 (optional)
  Buzzer - ─────────┼── GND
                    └─────────────────────────────┘
```

---

## 10. Receiver (ESP32 #1 – LoRa only)

The **receiver** is the first ESP32. It only needs ESP32 + LoRa + power; WiFi is built in. **Do not connect** GPS, SIM800L, button, LED, or buzzer.

### Option A – Right-side only (recommended for receiver)

Use **only the right column** of the ESP32 DevKit (USB at top). All LoRa wires go to one side for cleaner wiring. Default **`esp32_receiver/config.py`** uses this.

| LoRa SX1278 pin | Connect to ESP32 (right side) |
|-----------------|--------------------------------|
| **VCC**         | **3.3 V** (right column)       |
| **GND**         | **GND** (right column)         |
| **NSS (CS)**    | **GPIO 5**                     |
| **RST**         | **GPIO 15**                    |
| **DIO0**        | **GPIO 4**                     |
| **SCK**         | **GPIO 18**                    |
| **MISO**        | **GPIO 19**                    |
| **MOSI**        | **GPIO 22**                    |

### Option B – Same pins as sender (section 3)

If you prefer the same pinout as the patrol device: NSS=5, **RST=14**, DIO0=4, SCK=18, MISO=19, **MOSI=23**. Set in receiver `config.py`: `LORA_RST_PIN = 14`, `LORA_MOSI_PIN = 23` (and omit or set `LORA_SCK_PIN`/`LORA_MISO_PIN` to 18/19).

**Firmware:**  
- **MicroPython:** Use **`micropython/esp32_receiver/`**. Upload its files and run `main.py`. Set `WIFI_SSID`, `WIFI_PASS` (and optional `SERVER_URL`) in that folder’s `config.py`.  
- **Arduino:** Use **MODE_LORA_GATEWAY** and set WiFi and `SERVER_URL` so the receiver can POST to your Flask server.

---

## 11. Config / code pin mapping

| Stack | Config / sketch | Pin variables |
|-------|-----------------|----------------|
| **MicroPython (receiver)** | `micropython/esp32_receiver/config.py` | LoRa: `LORA_SS_PIN`, `LORA_RST_PIN`, `LORA_DIO0_PIN`, `LORA_SCK_PIN`, `LORA_MISO_PIN`, `LORA_MOSI_PIN` (default right-side: RST=15, MOSI=22). WiFi: `WIFI_SSID`, `WIFI_PASS`, `SERVER_URL`. |
| **MicroPython (sender)** | `micropython/esp32_sender/config.py` | LoRa + device: `LORA_*`, `GPS_*`, `BUTTON_PIN`, `LED_PIN`, `BUZZER_PIN`, `SIM800L_*`, `ADMIN_PHONE`. |
| **Arduino** | `arduino/patrol_monitoring/patrol_monitoring.ino` | `GPS_RX`, `GPS_TX`, `LORA_SS`, `LORA_RST`, `LORA_DIO0`, `BUTTON_PIN`; SPI uses default SCK/MISO/MOSI. |

Change the pin numbers in the relevant config or `.ino` if your wiring uses different GPIOs. **Sender** defaults: NSS=5, RST=14, DIO0=4, LED=2, GPS TX→16/RX→17, SIM800L TX→25/RX→26. **Receiver** defaults (right-side only): NSS=5, RST=15, DIO0=4, SCK=18, MISO=19, MOSI=22.

---

## 12. Live tracking (green dot on dashboard map)

The **green** marker is the patroller’s **last known GPS position** in Flask’s `device_tracks` table. It is updated by:

1. **`POST /api/track`** from the sender over WiFi on a timer (continuous “live” updates while patrolling), **or**
2. **Any emergency alert** that Flask stores (`POST /api/emergency` or LoRa → receiver → poll): the same coordinates are written to `device_tracks`, so you get a green dot at the **alert location** even when the sender never calls `/api/track`.

**Note:** LoRa carries alerts only; it does **not** push periodic GPS to the server. For a moving green dot without new alerts, enable WiFi tracking (`TRACKING_INTERVAL_SEC` + `FLASK_URL`) on the sender.

**Checklist if you see no green dot:**

1. **Sender `config.py`:** Set `FLASK_URL` to your PC’s Flask address (same as WiFi fallback), e.g. `http://192.168.1.100:5000/api/emergency`. Set `TRACKING_INTERVAL_SEC` to e.g. `15` (not `0`).
2. **Optional:** Set `TRACK_URL = "http://YOUR_PC_IP:5000/api/track"` explicitly if the auto-derived URL is wrong.
3. **GPS fix:** Tracking is skipped while latitude/longitude are `0,0`. Use the module outdoors or near a window until the GPS has a fix. In Thonny you should see **`Track OK -> ...`** when pings succeed.
4. **Same WiFi:** Sender ESP32 and the PC running Flask must be on the **same LAN** (e.g. both `192.168.1.x`).
5. **Flask reachable from LAN:** Run with host `0.0.0.0`, e.g. `python app.py` (already uses `0.0.0.0`) or `flask run --host=0.0.0.0`. On Windows, allow **inbound TCP on port 5000** in the firewall for your private network.
6. **Restart Flask** after updating code so the `device_tracks` table and API changes are loaded.

Red pins = **emergency alerts**; green = **live position** (last ping within ~15 minutes on the map).
