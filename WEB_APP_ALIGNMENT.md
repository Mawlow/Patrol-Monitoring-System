# Flask web app – alignment check

This document confirms that the **Flask server**, **API**, **dashboard**, and **hardware (MicroPython/Arduino)** are aligned.

---

## 1. POST /api/emergency (ingest alerts)

| Layer | Expects / Sends |
|-------|------------------|
| **Flask** `app.py` | JSON: `device_id`, `latitude`, `longitude` (required); `alert_type` (optional, default `"patrol_emergency"`). Returns `201` with `{ "success", "alert_id", "message" }`. |
| **Gateway** (MicroPython) | Parses LoRa payload `device_id,lat,lon,alert_type` and POSTs JSON: `device_id`, `latitude`, `longitude`, `alert_type`. Same field names and types. |
| **Device (LoRa)** | Sends over LoRa: `DEVICE_ID,lat,lon,ALERT_TYPE` (device_id and coordinates from hardware). |
| **Device (WiFi)** `patrol_device_wifi.py` | POSTs same JSON: `device_id`, `latitude`, `longitude`, `alert_type`. |

**Result:** All clients send the same JSON shape the API expects. No auth on this endpoint so the ESP32 gateway can POST.

---

## 2. GET /api/alerts (dashboard data)

| Layer | Expects / Returns |
|-------|-------------------|
| **Flask** `app.py` | Query: `limit`, `recent_seconds`. Returns `{ "alerts", "total_count", "acknowledged_count", "recent_device_ids" }`. Each alert: `id`, `device_id`, `latitude`, `longitude`, `alert_type`, `created_at`. |
| **models.py** | `get_all_alerts()` returns unacknowledged only; `get_recent_device_ids(seconds)` for sidebar. |
| **dashboard.js** | Uses `data.alerts`, `data.total_count`, `data.acknowledged_count`, `data.recent_device_ids`. Renders map markers from `alert.latitude`, `alert.longitude`; list and popup use `alert.id`, `alert.device_id`, `alert.created_at`. |

**Result:** Response shape matches what the dashboard expects. Template `dashboard.html` provides elements: `#map`, `#alerts-list`, `#alerts-pie-chart`, `#stat-total-alerts`, `#stat-devices`, `#stat-last-update`.

---

## 3. POST /api/alerts/<id>/acknowledge

| Layer | Expects / Returns |
|-------|-------------------|
| **Flask** `app.py` | `@login_required`; sets `acknowledged_at` for the given alert. Returns `200` or `404`. |
| **dashboard.js** | Calls `POST /api/alerts/{id}/acknowledge` with `credentials: "same-origin"`; then refetches alerts. |

**Result:** Dashboard acknowledge button and popup button match the API.

---

## 4. Database (models.py)

- **alerts:** `id`, `device_id`, `latitude`, `longitude`, `alert_type`, `created_at`, `acknowledged_at`.
- **insert_alert(device_id, latitude, longitude, alert_type)** used by `POST /api/emergency` and by the receiver poller when it fetches alerts from the ESP32.
- **No mock or seed data.** All alerts come from hardware: the ESP32 receiver (which gets data from patrol devices over LoRa) or from direct `POST /api/emergency` calls.

---

## 5. Summary

| Item | Status |
|------|--------|
| Emergency POST body (device_id, lat, lon, alert_type) | Aligned (Flask, gateway, device WiFi) |
| GET /api/alerts response shape | Aligned (Flask, dashboard.js) |
| Acknowledge endpoint and dashboard buttons | Aligned |
| Dashboard HTML IDs and JS selectors | Match |
| Receiver `SERVER_URL` → `http://...:5000/api/emergency` | Matches Flask route |

The Flask web app is aligned with the MicroPython gateway, patrol device (LoRa and WiFi), and dashboard. Use **WIRING.md** for hardware and **micropython/THONNY_TWO_ESP32.md** or **esp32_receiver/** / **esp32_sender/** for firmware.
