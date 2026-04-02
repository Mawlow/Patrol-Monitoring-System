# Patrol Monitoring System — Full setup guide

This document walks you through **installing the web server**, **connecting the ESP32 receiver**, **configuring the patrol device**, and **verifying** alerts and live map behavior.

**Related docs**

| Document | Purpose |
|----------|---------|
| **[WIRING.md](WIRING.md)** | Pin connections, LoRa, GPS, SIM800L, power |
| **[CONNECTION.md](CONNECTION.md)** | Flask ↔ receiver IP, network checks, test |
| **[README.md](README.md)** | Project overview, API examples, layout |
| **[PROJECT_LOGIC.md](PROJECT_LOGIC.md)** | End-to-end data flow (deep dive) |

---

## 1. What you are building

```
Patrol device (ESP32 + LoRa + GPS + button [+ optional GSM])
        │ LoRa packet (emergency)
        ▼
Receiver ESP32 (ESP32 + LoRa + WiFi)  ──HTTP──►  PC running Flask  ──►  Browser dashboard
```

- **Emergency alerts** (red markers, list): device → LoRa → receiver → Flask polls `http://RECEIVER_IP:8080/api/alerts` **or** device → WiFi → `POST /api/emergency`.
- **Live / last-known position** (green marker): updated when Flask stores an alert **and** when the sender posts `POST /api/track` on a timer (optional WiFi).

---

## 2. What you need

- **Computer:** Windows / macOS / Linux with **Python 3.8+**
- **Network:** Router WiFi (or LAN) so the **PC**, **receiver ESP32**, and **patrol ESP32** can be on the **same subnet** (e.g. all `192.168.1.x`)
- **Hardware:** Two ESP32 boards, two LoRa modules (matched frequency), patrol unit with GPS and button (see **WIRING.md**)
- **Cables / power:** USB for flashing; stable power for field tests

---

## 3. Install the web application (Flask)

### 3.1 Open the project folder

```powershell
cd "d:\PAID PROJECTS\Patrol Monitoring System\patrol-monitoring"
```

*(Adjust the path to match your machine.)*

### 3.2 Virtual environment (recommended)

**Windows (PowerShell)**

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

**macOS / Linux**

```bash
python3 -m venv venv
source venv/bin/activate
```

### 3.3 Install dependencies

```bash
pip install -r requirements.txt
```

### 3.4 Run the server (LAN-visible)

The patrol device and receiver must reach this PC by **IP**, not `localhost`.

```powershell
python app.py
```

Or:

```bash
flask --app app run --host 0.0.0.0 --port 5000
```

- **On the PC:** open `http://127.0.0.1:5000`
- **Find your PC’s LAN IP** (e.g. `192.168.1.100` in Windows: `ipconfig`). You will use this in ESP32 `config.py` as the Flask host.

### 3.5 Windows firewall

Allow **inbound TCP on port 5000** (private network) so ESP32 devices can call `http://YOUR_PC_IP:5000/...`.

---

## 4. First login (admin account)

1. Open the site in a browser.
2. On first run, create the **admin** account (username + password, min 6 characters).
3. Log in to the **Dashboard**.

The database file **`database.db`** is created automatically (tables: `alerts`, `users`, `settings`, `device_tracks`).

---

## 5. Link Flask to the receiver (Settings)

Flask **pulls** alerts from the receiver; it does not wait for the receiver to push.

1. Flash and run **`micropython/esp32_receiver/main.py`** on the **receiver** board.
2. In **Thonny Shell** (115200 baud), note the line like:  
   `>>> RECEIVER IP: 192.168.1.50 <<<`  
   **This line appears only after WiFi connects.** If you see `WiFi: failed` instead, fix `WIFI_SSID` / `WIFI_PASS` in `esp32_receiver/config.py` (see **[CONNECTION.md](CONNECTION.md)**).
3. In the dashboard go to **Settings**.
4. Enter:
   - **Receiver IP:** e.g. `192.168.1.50`
   - **Port:** `8080` (must match `HTTP_SERVER_PORT` in `esp32_receiver/config.py`)
   - **Poll interval:** e.g. `5` seconds
5. **Save settings**.
6. Click **Test connection**. You should see JSON or a success message.

Details and troubleshooting: **[CONNECTION.md](CONNECTION.md)**.

**Optional env vars** (if you prefer not to use Settings): `RECEIVER_IP`, `RECEIVER_PORT`, `RECEIVER_POLL_INTERVAL`. Settings in the dashboard override when set.

---

## 6. Configure the receiver ESP32 (MicroPython)

Edit **`micropython/esp32_receiver/config.py`**:

| Setting | Purpose |
|---------|---------|
| `WIFI_SSID` / `WIFI_PASS` | Same WiFi as the PC (typical) |
| `HTTP_SERVER_PORT` | Default `8080` — must match Flask Settings |
| LoRa `LORA_*` | Frequency, sync word, SF, BW — **must match the patrol device** |
| Pins `LORA_*_PIN` | Must match your wiring (**WIRING.md**; receiver may use different RST/MOSI than sender) |
| `SERVER_URL` | Optional `http://YOUR_PC_IP:5000/api/emergency` if you want the receiver to POST as well as serve GET; Flask polling alone is enough for the dashboard |

Upload all receiver files from `esp32_receiver/` (including `lora_sx127x.py`, etc.), then run **`main.py`**.

---

## 7. Configure the patrol device / sender (MicroPython)

Edit **`micropython/esp32_sender/config.py`**:

| Setting | Purpose |
|---------|---------|
| `DEVICE_ID` | Unique name shown on dashboard (e.g. `patrol_01`) |
| `WIFI_SSID` / `WIFI_PASS` | For **WiFi fallback** and **live tracking** |
| `FLASK_URL` | `http://YOUR_PC_IP:5000/api/emergency` — used if LoRa fails **and** for deriving `/api/track` |
| `TRACKING_INTERVAL_SEC` | e.g. `15` to send GPS every 15s over WiFi; `0` disables |
| `TRACK_URL` | Optional explicit `http://YOUR_PC_IP:5000/api/track` |
| LoRa `LORA_*` | **Same** frequency, sync word, SF, BW, coding rate as receiver |
| GPS / button / LED pins | Match **WIRING.md** |

Upload `esp32_sender/` files and run **`main.py`** (or your entry script that runs `patrol_device.run()`).

**GPS:** Live tracking pings are skipped while latitude/longitude are `0,0` (no fix). Test near a window or outdoors.

---

## 8. LoRa parameters must match

On **both** boards, these must agree:

- `LORA_FREQ_MHZ` (e.g. 433)
- `LORA_SYNC_WORD`
- `LORA_SF`, `LORA_BW_KHZ`, `LORA_CODING_RATE`

Pin numbers **can** differ between boards; RF settings cannot.

---

## 9. Verify the system

| Step | What to check |
|------|----------------|
| 1 | Flask terminal: no repeated `Receiver poll failed` (fix IP/network if yes) |
| 2 | Receiver serial: `Serving GET /api/alerts` and valid WiFi IP |
| 3 | Long-press emergency on patrol device (~2.5 s) |
| 4 | Flask terminal: `Alert from receiver: ... -> dashboard` **or** WiFi POST success on device |
| 5 | Dashboard: new row under **Latest Alerts** and red pin on map |
| 6 | Green “patroller” marker: appears after an alert is stored **or** after successful `POST /api/track` |
| 7 | **Center on device** / legend: green = last known / live position; red = emergency |

---

## 10. Optional: SMS (SIM800L)

On the **patrol device only**, set `ADMIN_PHONE` and UART pins in `esp32_sender/config.py`. See **WIRING.md** and **README.md**. The server does not send SMS.

---

## 11. Production hints

- Set a strong **`SECRET_KEY`** environment variable for Flask.
- Use HTTPS in front of the app if exposed beyond the LAN.
- Change default passwords; restrict who can reach the dashboard.

---

## 12. Troubleshooting (short)

| Symptom | Likely fix |
|---------|------------|
| No alerts on dashboard | Receiver IP wrong in Settings; receiver not on same network; `main.py` not running; LoRa mismatch |
| Alerts but no green dot | Before fix: only `/api/track` updated the map. **Current app:** green dot updates when alerts are ingested; restart Flask after updates. For **moving** green dot without new alerts, enable `TRACKING_INTERVAL_SEC` + WiFi + GPS fix |
| Device cannot reach Flask | Use PC **LAN IP**, not `127.0.0.1`; open firewall port 5000 |
| `Track OK` never in Thonny | No GPS fix (0,0); or `TRACKING_INTERVAL_SEC` / `FLASK_URL` wrong |
| Dashboard “Failed to load alerts” | Logged out — sign in again |

For hardware-specific issues, use **WIRING.md** and **`micropython/TESTING.md`**.
