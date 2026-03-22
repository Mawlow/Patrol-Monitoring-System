# Patrol Monitoring System – Project Logic

This document explains how the system works end-to-end: hardware, data flow, backend, and dashboard.

---

## 1. High-Level Architecture

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│  SENDER (ESP32 #1)                     RECEIVER (ESP32 #2)                       │
│  • GPS (NEO-6M)                        • LoRa RX (same freq, sync word)          │
│  • Emergency button                    • WiFi → gets IP on your LAN               │
│  • LoRa TX (SX1276/78)                 • HTTP server on port 8080                 │
│  • Optional: LED, buzzer, SIM800L SMS  • Serves GET /api/alerts (JSON buffer)     │
└──────────────┬────────────────────────────────────┬──────────────────────────────┘
               │ LoRa radio (433 MHz)                │
               │ payload: "device_id,lat,lon,type"   │
               └────────────────────────────────────┘
                                                    │
                                                    ▼
┌─────────────────────────────────────────────────────────────────────────────────┐
│  FLASK WEB APP (your PC or server)                                                │
│  • Background thread: polls receiver at RECEIVER_IP:8080/api/alerts every N sec   │
│  • Inserts new alerts into SQLite (deduplicated)                                  │
│  • Serves dashboard (HTML/JS), login/register, settings                           │
│  • API: GET /api/alerts, POST acknowledge, POST clear, receiver status             │
└──────────────┬──────────────────────────────────────────────────────────────────┘
               │
               ▼
┌─────────────────────────────────────────────────────────────────────────────────┐
│  DASHBOARD (browser)                                                               │
│  • Polls Flask GET /api/alerts every 3 s                                           │
│  • Shows map (Leaflet) with red pins, alert list, pie chart, receiver status       │
│  • Acknowledge / Clear all                                                         │
└─────────────────────────────────────────────────────────────────────────────────┘
```

- **Sender**: portable unit with GPS + button; on long-press it sends one LoRa packet with device id, lat, lon, alert type.
- **Receiver**: stays in one place (e.g. office), receives LoRa, buffers alerts in memory, exposes them over HTTP.
- **Flask**: bridges receiver and dashboard: polls the receiver, stores alerts in a database, serves the web UI and APIs.
- **Dashboard**: browser UI that shows alerts on a map and list, with acknowledge/clear.

---

## 2. End-to-End Data Flow

1. **User holds emergency button** on the sender for ~2.5 s (configurable).
2. **Sender** reads current **GPS** (lat/lon from NMEA), builds payload string:  
   `device_id,lat,lon,alert_type`  
   e.g. `patrol_01,10.229692,123.767700,patrol_emergency`.
3. **Sender** sends this string over **LoRa** (same frequency and sync word as receiver).
4. **Receiver** gets the LoRa packet, **parses** the payload to get device_id, lat, lon, alert_type, **appends** to an in-memory buffer (with duplicate check), and optionally POSTs to a server if `SERVER_URL` is set.
5. **Flask poller** (background thread) periodically does **GET http://RECEIVER_IP:8080/api/alerts**. It receives the buffer as JSON, **deduplicates** (by device_id + rounded lat/lon and by DB “recent same location”), and **inserts** new alerts into **SQLite** with UTC timestamp.
6. **Dashboard** in the browser **polls GET /api/alerts** every 3 s, gets alerts from the **database** (unacknowledged only), and updates the **map** (red pins), **alert list**, **stats**, and **receiver status**.

**Primary path:** Button → LoRa → Receiver buffer → Flask poller → Database → Dashboard.  
**WiFi fallback:** Button → WiFi → Flask `/api/emergency` → Database → Dashboard (used automatically when LoRa send fails and `FLASK_URL` is configured in sender config).

---

## 3. Sender Logic (ESP32 + MicroPython)

**Entry:** `main.py` runs `patrol_device.run()`.

**Components:**

- **GPS**  
  - UART reads NMEA lines from the NEO-6M.  
  - `gps_parse.parse_nmea_line()` parses `$GPGGA` / `$GPRMC`, converts DDMM.MMMM to decimal degrees, returns `(lat, lon)` or `(None, None)` when no fix.  
  - `read_gps()` is called every loop; when a valid fix is seen, global `lat`, `lon` are updated.

- **Button**  
  - GPIO input (pull-up). “Pressed” = low.  
  - On first press, `button_pressed_at = time.ticks_ms()`.  
  - When `time.ticks_diff(now, button_pressed_at) >= LONG_PRESS_MS` (e.g. 2500 ms) and not already sent for this press, **one** emergency is sent and `sent_this_press = True` so the same hold doesn’t send again until release.

- **Payload**  
  - Format: `"{device_id},{lat:.6f},{lon:.6f},{alert_type}"`  
  - Example: `patrol_01,10.229692,123.767700,patrol_emergency`.

- **LoRa (primary)**  
  - `lora_sx127x`: init, set frequency, sync word, **modem config** (SF, BW, coding rate for range), **TX power** (e.g. 17 dBm).  
  - `lora.send(payload)` encodes string to bytes, writes to FIFO, switches to TX, waits for TX-done IRQ.  
  - Returns `True` on success, `False` on timeout/failure.

- **WiFi fallback (if LoRa fails)**  
  - If `lora.send()` returns `False` and `FLASK_URL` is set in config:  
    1. Connect to WiFi (`WIFI_SSID` / `WIFI_PASS`).  
    2. HTTP POST a JSON alert to Flask's `POST /api/emergency` endpoint (same JSON the receiver would produce).  
    3. Flask inserts the alert into the database directly—no receiver involved.  
  - This way the alert still reaches the dashboard even when LoRa is out of range.

- **Optional**  
  - **SMS**: if `ADMIN_PHONE` is set, after LoRa/WiFi it sends an SMS via SIM800L with a Google Maps link.  
  - **Feedback**: LED blink and/or buzzer beeps after send.

**Loop:**  
Continuously: `read_gps()`; read button; if long-press and not yet sent → `send_emergency()` (LoRa → WiFi fallback → optional SMS → feedback); `sleep_ms(20)`.

---

## 4. Receiver Logic (ESP32 + MicroPython)

**Entry:** `main.py` runs `lora_gateway.run()`.

**Startup:**

- Connect **WiFi** (STA, from config).
- Init **LoRa** (same freq, sync word, **same modem config** as sender; no TX power needed).
- `lora.begin_receive()` → continuous RX mode.
- Start **TCP server** on port 8080 (or `HTTP_SERVER_PORT`).

**Main loop:**

1. **HTTP:** If a client connects, read request. If it’s `GET /api/alerts`, respond with JSON:  
   `{"alerts": ALERTS_BUFFER}`.  
   So Flask (or any client) gets the current list of received alerts.
2. **LoRa:** `lora.recv_packet()`. If a packet is received:
   - **Parse payload:**  
     - Try decode as string and split by comma: `device_id, lat, lon, alert_type` (parts[0], parts[1], parts[2], parts[3]).  
     - Validate two floats in valid lat/lon ranges; if decode fails or no valid floats, use a **raw-byte scanner** to find two numbers that look like lat/lon (with decimal, in range).
   - **Deduplicate:** If the last buffer entry has the same `(device_id, round(lat,5), round(lon,5))`, do **not** append (avoids duplicate from same LoRa packet received twice).
   - **Append** `{device_id, latitude, longitude, alert_type}` to `ALERTS_BUFFER` (and trim to max size).
   - Optionally **POST** to `SERVER_URL` if set.

So the receiver is a **LoRa → in-memory buffer → HTTP** bridge. It does not run a database; Flask does.

---

## 5. Flask Backend Logic (Python)

**Startup:**

- `init_db()`: create SQLite tables (`alerts`, `users`, `settings`) if missing.
- Start **daemon thread** `_poll_receiver()`.

**Poller (`_poll_receiver`):**

- Sleep for **poll interval** (from settings or env, e.g. 5 s).
- If no receiver IP configured, skip.
- **GET** `http://RECEIVER_IP:PORT/api/alerts`.
- For each alert in the response:  
  - Build key `(device_id, round(lat,5), round(lon,5))`.  
  - If key already in **in-memory set** `_receiver_seen`, skip (avoid duplicate from repeated polls).  
  - Call `insert_alert(device_id, lat, lon, alert_type)`.  
  - Add key to `_receiver_seen` (and trim set size if needed).  
- On success, update `_receiver_last_ok` (for “receiver connected” indicator).

**Database (models):**

- **Alerts:** `id`, `device_id`, `latitude`, `longitude`, `alert_type`, `created_at` (UTC), `acknowledged_at`.  
- **insert_alert:**  
  - If `has_recent_alert_at(device_id, lat, lon)` (same device, same location rounded to 4 decimals, unacknowledged, within last 10 min) → **do not insert** (DB-level dedup).  
  - Else insert with `created_at = _utc_now_iso()`.
- **get_all_alerts:** unacknowledged only, ordered by `created_at` DESC.
- **set_alert_acknowledged(alert_id):** set `acknowledged_at = now`.
- **clear_all_alerts:** delete all rows.
- **Settings:** key-value (e.g. `receiver_ip`, `receiver_port`, `receiver_poll_interval`).

**Auth:**

- **First user:** no users → redirect to **register**. After register, one admin exists.
- **Later:** **login** required for dashboard and settings; session stores `user_id` and `username`.
- **logout** clears session.

**Routes:**

- `/`, `/dashboard` → dashboard HTML (login required).
- `/settings` → GET/POST receiver IP, port, poll interval (saved to DB).
- `/api/alerts` → GET: list of unacknowledged alerts (+ counts, recent device ids). Response uses **ISO 8601 UTC** for `created_at` so the browser can show local time.
- `/api/alerts/<id>/acknowledge` → POST: mark one alert acknowledged.
- `/api/alerts/clear` → POST: delete all alerts.
- `/api/receiver-status` → GET: receiver IP, whether “connected” (last successful poll within ~30 s).
- `/api/receiver-test` → GET: one-off test of GET to receiver’s `/api/alerts`.
- `/api/emergency` → POST JSON: direct insert of an alert (e.g. for testing or another client).

So Flask is the **single source of truth** for “what alerts to show” (database), and it **feeds** that from the receiver by polling.

---

## 6. Dashboard Logic (Browser JS)

**Initialization:**

- Init **Leaflet** map (default: Cebu City), tile layer, empty layer for markers.
- Fetch alerts once and fetch receiver status once.
- Start **intervals:** fetch alerts and receiver status every **3 s**.

**Fetch alerts (`GET /api/alerts`):**

- Parse JSON.  
- **New-alert toast:** if current alert IDs include IDs that weren’t in the previous set, show a short “New alert from patrol_01” toast.  
- **Stats:** total count, acknowledged count, “last update” time, pie chart (active vs acknowledged).  
- **Receiver status:** from `/api/receiver-status` (or derived): show green/gray dot and “Connected” / “Not connected” / “Not configured”.  
- **List:** render first 20 alerts (device_id, formatted time, Acknowledge button).  
- **Map:** clear markers; for each alert add a **red pin** at (lat, lon) with popup (device, coords, time, link to Google Maps, Acknowledge). If there are alerts, fit map to markers.

**Time display:**  
`created_at` comes as ISO 8601 with Z (UTC). Frontend uses `new Date(isoString).toLocaleString(...)` so the user sees **local** time.

**Acknowledge:**  
POST `/api/alerts/<id>/acknowledge` then refetch alerts so the list/map update (alert moves to “acknowledged” and disappears from the active list).

**Clear all:**  
Confirm; POST `/api/alerts/clear` then refetch.

So the dashboard is a **polling client** of the Flask API and never talks to the ESP32 receiver directly.

---

## 7. Deduplication and Time

**Why duplicates can appear**

- Same LoRa packet received more than once.  
- Poller fetches the same buffer several times.  
- Multiple button presses at same location in a short time.

**Where we deduplicate**

1. **Receiver:** Before appending to `ALERTS_BUFFER`, if the last entry has the same `(device_id, round(lat,5), round(lon,5))`, skip.  
2. **Flask poller:** In-memory set `_receiver_seen` keyed by `(device_id, round(lat,5), round(lon,5))`; skip insert if key already seen.  
3. **Database:** `insert_alert` calls `has_recent_alert_at`; if an unacknowledged alert at the same device and location (rounded to 4 decimals) exists within the last 10 minutes, skip insert.

**Time**

- All new alerts are stored with **UTC** `created_at` (set in Flask when inserting).  
- API returns `created_at` as **ISO 8601 with Z**.  
- Dashboard shows time in the **user’s local timezone** via `toLocaleString()`.

---

## 8. Configuration Summary

| Where        | What                                                                 |
|-------------|----------------------------------------------------------------------|
| **Sender**  | LoRa freq, sync word, SF/BW/CR, TX power; GPS/button/LED/buzzer pins; device_id, alert_type; long-press duration; **WiFi fallback**: WIFI_SSID, WIFI_PASS, FLASK_URL (set to Flask server LAN IP + port, or None to disable); optional ADMIN_PHONE, SIM800L pins. |
| **Receiver**| Same LoRa freq, sync word, SF/BW/CR (must match sender); WiFi SSID/pass; HTTP port; optional SERVER_URL. |
| **Flask**   | SECRET_KEY; optional env RECEIVER_IP, RECEIVER_PORT, RECEIVER_POLL_INTERVAL (overridden by Settings in DB). |
| **Settings**| receiver_ip, receiver_port, receiver_poll_interval (saved in DB, used by poller and dashboard). |

---

## 9. File Roles (Quick Reference)

| Layer       | Files / Roles |
|------------|----------------|
| **Sender** | `main.py` → `patrol_device.run()`; `patrol_device.py` (GPS read, button, send); `gps_parse.py` (NMEA); `lora_sx127x.py` (LoRa); `config.py`. |
| **Receiver** | `main.py` → `lora_gateway.run()`; `lora_gateway.py` (LoRa RX, buffer, HTTP server, parse payload); `lora_sx127x.py`; `config.py`. |
| **Flask**  | `app.py` (routes, poller, auth); `models.py` (DB, alerts, users, settings). |
| **Dashboard** | `templates/dashboard.html`, `base.html`; `static/js/dashboard.js` (map, list, poll, acknowledge, clear); `static/css/style.css`. |
| **Settings** | `templates/settings.html`; settings saved via Flask and read by poller. |

This is the logic of the project: from button press and GPS on the sender, through LoRa and the receiver buffer, to the Flask database and the dashboard map and list.
