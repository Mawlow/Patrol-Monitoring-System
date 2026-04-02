# Flask server ↔ ESP32 receiver connection

For alerts (from the patrol button) to appear on the dashboard, the **Flask server** must be able to reach the **ESP32 receiver** on your network.

## Checklist

1. **Receiver is running**
   - On the **receiver** ESP32, run **main.py** (from the `esp32_receiver` folder).
   - You should see: `>>> RECEIVER IP: 192.168.x.x <<<` and `Serving GET /api/alerts on port 8080`.

   **If you never see `RECEIVER IP`:**
   - The IP is printed **only after WiFi connects**. Wrong `WIFI_SSID` / `WIFI_PASS` in `config.py` → you get `WiFi: failed` and **no IP line** (fix credentials, same band as your router, then soft-reset).
   - Open **Thonny → View → Shell** (or serial monitor) at **115200 baud**; without the Shell you will not see prints.
   - If the board **crashes on boot** (traceback before “Patrol receiver starting”), fix LoRa wiring/import errors first — `run()` never reaches the IP print.

2. **Settings in the dashboard**
   - Open the web dashboard → **Settings**.
   - Enter the **receiver IP** exactly as shown (e.g. `192.168.1.8`).
   - Set **port** to `8080` (same as in the receiver’s config).
   - Click **Save settings**.

3. **Same network**
   - The **computer running Flask** (where you run `python app.py`) and the **ESP32 receiver** must be on the **same network**:
     - Same WiFi, or
     - Same LAN (e.g. PC and ESP32 both get 192.168.1.x from the same router).
   - If the PC is on Ethernet (e.g. 192.168.0.x) and the ESP32 is on WiFi (192.168.1.x), they might not see each other unless your router routes between subnets. Easiest is to use the **same WiFi** for both.

4. **Test the connection**
   - In **Settings**, click **Test connection**.
   - If it succeeds: “Connected. Receiver returned X alert(s)…”
   - If it fails: read the message (timeout = receiver not reachable; connection refused = wrong port or main.py not running; no route = different network).

5. **Flask console**
   - When you run `python app.py`, watch the terminal:
     - `Receiver poll failed: ...` = server cannot reach the receiver (use the error to fix IP/network/port).
     - `Alert from receiver: patrol_01 at ... -> dashboard` = an alert was fetched and added to the dashboard.

## Quick test from the PC (optional)

From the same machine that runs Flask, you can test if the receiver is reachable:

- **Windows (PowerShell):** `Invoke-WebRequest -Uri "http://192.168.1.8:8080/api/alerts" -UseBasicParsing`
- **Browser:** open `http://192.168.1.8:8080/api/alerts` (you should see JSON like `{"alerts":[]}`).

If that fails, the Flask server will also fail to reach the receiver. Fix network/IP/port first, then alerts will flow.
