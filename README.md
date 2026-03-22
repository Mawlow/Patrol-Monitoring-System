# Patrol Monitoring System – Web Server

Web dashboard for patrol emergency alerts. **Admin monitors the website**; when an officer presses the **emergency button** on the hardware (ESP32 + LoRa + GSM SIM800L), the **admin is notified on the dashboard** and can also receive an **SMS alert**.

### Setup (step-by-step)

**→ See [SETUP.md](SETUP.md)** for the full install: Python/Flask, firewall, first login, dashboard **Settings** (receiver IP), MicroPython sender/receiver config, LoRa matching, and verification.

---

## System scenario (two ESP32 boards)

The hardware uses **two ESP32** boards:

1. **ESP32 #1 – Receiver**  
   Contains: **ESP32 + LoRa** only.  
   - Receives LoRa packets from the patrol device.  
   - Connects to WiFi and POSTs each alert to the web server.  
   - No GPS, no GSM, no button on this board.

2. **ESP32 #2 – Patrol device (officer unit)**  
   Contains: **ESP32 + LoRa + GSM SIM800L + GPS + emergency button** (and optional LED/buzzer).  
   - When the officer **presses the button** (held 2–3 seconds):  
     - Sends the alert over **LoRa** to the receiver (ESP32 #1).  
     - Sends **SMS** to the admin phone via **SIM800L** (GSM on this device only).  
   - The receiver then forwards the alert to the server, and the **dashboard** shows the new alert and location.

**Flow:** Patrol device (button) → LoRa → Receiver (ESP32+LoRa) → WiFi → Web server → Dashboard. SMS is sent only from the patrol device (SIM800L).

---

## Prerequisites

- **Python 3.8+**
- A terminal or command prompt

---

## 1. Open the project folder

```bash
cd patrol-monitoring
```

*(Use the full path to your project if needed, e.g. `cd "d:\PAID PROJECTS\Patrol Monitoring System\patrol-monitoring"`.)*

---

## 2. Create a virtual environment (recommended)

**Windows (PowerShell):**
```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

**Windows (Command Prompt):**
```cmd
python -m venv venv
venv\Scripts\activate.bat
```

**macOS / Linux:**
```bash
python3 -m venv venv
source venv/bin/activate
```

After activation, your prompt should start with `(venv)`.

---

## 3. Install dependencies

```bash
pip install -r requirements.txt
```

---

## 4. Connect Flask to the ESP32 receiver (receiver IP)

**The IP address of the ESP32 receiver (when it is running) is put in the Flask web server so the two connect.**

1. Run the **receiver** ESP32 first (Thonny → run `main.py` in `esp32_receiver`). When it connects to WiFi it will print something like:
   ```
   >>> RECEIVER IP: 192.168.1.50 <<<
       Put this IP in the Flask server (RECEIVER_IP) to connect the two.
   ```
2. **Copy that IP** and set it when you start the Flask server (receiver and PC must be on the same WiFi):
   - **Windows (PowerShell):** `$env:RECEIVER_IP = "192.168.1.50"` then `python app.py`
   - **Windows (CMD):** `set RECEIVER_IP=192.168.1.50` then `python app.py`
   - **macOS/Linux:** `RECEIVER_IP=192.168.1.50 python app.py`
3. Flask will then poll **http://RECEIVER_IP:8080/api/alerts** and show alerts on the dashboard. Optional: `RECEIVER_PORT=8080`, `RECEIVER_POLL_INTERVAL=5`.

---

## 5. Run the web server

```bash
python app.py
```

Or with Flask’s run command:

```bash
flask --app app run --host 0.0.0.0 --port 5000
```

You should see something like:

```
 * Running on http://127.0.0.1:5000
```

- Open a browser and go to: **http://127.0.0.1:5000**
- On another device on the same network, use: **http://YOUR_PC_IP:5000** (replace with your computer’s local IP, e.g. `192.168.1.100`).

---

## 6. First-time setup (admin account)

1. When you open the site for the first time, you are sent to **Create Admin Account**.
2. Enter a **username** and **password** (at least 6 characters).
3. Click **Register admin**.
4. You are logged in and see the **dashboard**.

Only one admin account can be created. After that, new visitors see the **Login** page instead of Register.

---

## 7. Using the dashboard

- **Total Emergency Alerts** – Count and pie chart (active vs acknowledged).
- **Patrol Devices Reporting** – Number of devices that reported in the last 5 minutes.
- **Latest Alerts** – List of active alerts; click **Acknowledge** to clear one (it disappears from the list and map).
- **Map** – Patrol locations; click a marker for details and **Open in Google Maps** or **Acknowledge**.

Data refreshes every 5 seconds.

**Alignment:** The Flask API, dashboard, and ESP32 gateway/device payloads are aligned. See **[WEB_APP_ALIGNMENT.md](WEB_APP_ALIGNMENT.md)** for the check.

---

## 8. API for devices (emergency alerts)

IoT devices or gateways send alerts with a **POST** request.

**Endpoint:** `POST /api/emergency`  
**Content-Type:** `application/json`

**Request body (use data from your hardware):**

```json
{
  "device_id": "<device_id_from_ESP32>",
  "latitude": <latitude_from_GPS>,
  "longitude": <longitude_from_GPS>,
  "alert_type": "patrol_emergency"
}
```

**Example (PowerShell) – replace with your device ID and coordinates:**

```powershell
Invoke-RestMethod -Uri "http://127.0.0.1:5000/api/emergency" -Method POST -ContentType "application/json" -Body '{"device_id":"<device_id>","latitude":<lat>,"longitude":<lon>,"alert_type":"patrol_emergency"}'
```

**Example (curl):**

```bash
curl -X POST http://127.0.0.1:5000/api/emergency -H "Content-Type: application/json" -d '{"device_id":"<device_id>","latitude":<lat>,"longitude":<lon>,"alert_type":"patrol_emergency"}'
```

Successful response: `201` with `{"success": true, "alert_id": 1, "message": "Emergency alert recorded"}`.

---

## 9. Database

- The app uses **SQLite**.
- The database file **`database.db`** is created automatically in the `patrol-monitoring` folder on first run.
- Tables: `alerts`, `users`, `settings` (e.g. receiver IP), `device_tracks` (last known / live map positions).
- Alerts are added when the ESP32 receiver forwards them (or via POST `/api/emergency`). No mock data is seeded.

---

## 10. Optional: environment variables

- **`SECRET_KEY`** – Used for session cookies. Set in production.
- **`PORT`** – Port for the server (default `5000`).
- **`RECEIVER_IP`** – ESP32 receiver’s IP (e.g. `192.168.1.50`). Flask polls this address for alerts. Required for “Flask connects to receiver” mode.
- **`RECEIVER_PORT`** – Receiver’s HTTP port (default `8080`).
- **`RECEIVER_POLL_INTERVAL`** – Seconds between polls (default `5`).

---

## 11. Project layout

```
patrol-monitoring/
├── app.py              # Flask app and routes
├── models.py           # Database and alerts logic
├── requirements.txt
├── database.db         # Created on first run
├── README.md           # This file
├── SETUP.md            # Full system setup (Flask + ESP32 + network)
├── CONNECTION.md       # Flask ↔ receiver connection
├── templates/          # HTML (dashboard, login, register)
├── static/
│   ├── css/
│   ├── js/
│   └── images/         # e.g. radio.png for dashboard icon
├── arduino/            # Arduino hardware code (see arduino/README.txt)
└── micropython/        # Two folders: esp32_receiver/ and esp32_sender/ (see micropython/README.md)
```

---

## Wiring: two ESP32 boards

See **[WIRING.md](WIRING.md)** for the full wiring guide:

- **Receiver (ESP32 #1):** ESP32 + LoRa only (same LoRa pins on both boards).
- **Patrol device (ESP32 #2):** ESP32 + LoRa + GPS NEO-6M + GSM SIM800L + emergency button + LED/buzzer.

Pin-to-pin tables and power notes are in WIRING.md.

---

## Hardware: ESP32 + LoRa + SIM800L + button (GSM/SMS on device only)

**SMS is sent from the hardware only** (no GSM code on the server). The device uses **SIM800L** to send an SMS to the admin when the button is pressed. In **micropython/esp32_sender/config.py** set:

- `ADMIN_PHONE` = admin mobile (e.g. `"+639171234567"`)
- `SIM800L_TX_PIN` / `SIM800L_RX_PIN` = UART1 pins (e.g. 25, 26)

Upload **sim800l_sms.py** and wire the SIM800L (see **WIRING.md**). When the officer triggers an alert, the dashboard updates and the device sends the SMS to the admin phone.

---

## Troubleshooting

- **“Address already in use”** – Port 5000 is in use. Stop the other program or set `PORT` to another port (e.g. 5001).
- **Dashboard shows “Failed to load alerts”** – You may have been logged out. Go to the login page and sign in again.
- **IoT device cannot reach server** – Ensure the device uses the PC’s **local IP** (e.g. `http://192.168.1.100:5000`), and that the firewall allows incoming connections on that port.

For hardware setup (ESP32, GPS, LoRa, gateway), see **`arduino/README.txt`**.
