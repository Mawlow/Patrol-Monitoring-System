# Patrol Monitoring System – Web Server

Web dashboard for patrol emergency alerts (GPS + LoRa). Admins log in to see alerts on a map and acknowledge them.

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

## 4. Run the web server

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

## 5. First-time setup (admin account)

1. When you open the site for the first time, you are sent to **Create Admin Account**.
2. Enter a **username** and **password** (at least 6 characters).
3. Click **Register admin**.
4. You are logged in and see the **dashboard**.

Only one admin account can be created. After that, new visitors see the **Login** page instead of Register.

---

## 6. Using the dashboard

- **Total Emergency Alerts** – Count and pie chart (active vs acknowledged).
- **Patrol Devices Reporting** – Number of devices that reported in the last 5 minutes.
- **Latest Alerts** – List of active alerts; click **Acknowledge** to clear one (it disappears from the list and map).
- **Map** – Patrol locations; click a marker for details and **Open in Google Maps** or **Acknowledge**.

Data refreshes every 5 seconds.

---

## 7. API for devices (emergency alerts)

IoT devices or gateways send alerts with a **POST** request.

**Endpoint:** `POST /api/emergency`  
**Content-Type:** `application/json`

**Example body:**

```json
{
  "device_id": "patrol_01",
  "latitude": 10.3157,
  "longitude": 123.8854,
  "alert_type": "patrol_emergency"
}
```

**Example (PowerShell):**

```powershell
Invoke-RestMethod -Uri "http://127.0.0.1:5000/api/emergency" -Method POST -ContentType "application/json" -Body '{"device_id":"patrol_01","latitude":10.3157,"longitude":123.8854,"alert_type":"patrol_emergency"}'
```

**Example (curl):**

```bash
curl -X POST http://127.0.0.1:5000/api/emergency -H "Content-Type: application/json" -d "{\"device_id\":\"patrol_01\",\"latitude\":10.3157,\"longitude\":123.8854,\"alert_type\":\"patrol_emergency\"}"
```

Successful response: `201` with `{"success": true, "alert_id": 1, "message": "Emergency alert recorded"}`.

---

## 8. Database

- The app uses **SQLite**.
- The database file **`database.db`** is created automatically in the `patrol-monitoring` folder on first run.
- Tables: `alerts`, `users`.
- If the alerts table is empty on startup, **mock alerts** are added so you can test the dashboard.

---

## 9. Optional: environment variables

- **`SECRET_KEY`** – Used for session cookies. Set in production, e.g.:
  ```bash
  set SECRET_KEY=your-long-random-secret-key
  ```
- **`PORT`** – Port for the server (default `5000`):
  ```bash
  set PORT=8080
  ```

---

## 10. Project layout

```
patrol-monitoring/
├── app.py              # Flask app and routes
├── models.py           # Database and alerts logic
├── requirements.txt
├── database.db         # Created on first run
├── README.md           # This file
├── templates/          # HTML (dashboard, login, register)
├── static/
│   ├── css/
│   ├── js/
│   └── images/         # e.g. radio.png for dashboard icon
└── arduino/            # Hardware code (see arduino/README.txt)
```

---

## Troubleshooting

- **“Address already in use”** – Port 5000 is in use. Stop the other program or set `PORT` to another port (e.g. 5001).
- **Dashboard shows “Failed to load alerts”** – You may have been logged out. Go to the login page and sign in again.
- **IoT device cannot reach server** – Ensure the device uses the PC’s **local IP** (e.g. `http://192.168.1.100:5000`), and that the firewall allows incoming connections on that port.

For hardware setup (ESP32, GPS, LoRa, gateway), see **`arduino/README.txt`**.
