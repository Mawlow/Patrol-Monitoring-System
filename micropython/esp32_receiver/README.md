# ESP32 Receiver (Board 1)

**Hardware:** ESP32 + LoRa SX127x only. Receives LoRa packets and **serves alerts over HTTP**. **Flask connects to this receiver’s IP** to get alerts.

## Thonny

1. Open folder `esp32_receiver` in Thonny.
2. Edit `config.py`: set `WIFI_SSID`, `WIFI_PASS`. (Optional: set `SERVER_URL` if you also want the receiver to POST to a server.)
3. Upload to the ESP32: `config.py`, `main.py`, `lora_sx127x.py`, `lora_gateway.py`.
4. Run `main.py`.
5. In the Thonny shell you will see **Receiver IP: 192.168.x.x** — use this IP in Flask (see below).

The receiver listens on port **8080** and serves **GET /api/alerts** (JSON). Flask polls this address to pull alerts into the web app.

## Flask (web server) connection

- **The ESP32 receiver’s IP (when running) is put in the Flask web server so the two connect.**
- When the receiver runs, it prints **RECEIVER IP: 192.168.x.x**. Copy that IP.
- Set **RECEIVER_IP** in Flask to that value (e.g. `192.168.1.50`).
- Example (Windows PowerShell, before starting Flask):
  ```powershell
  $env:RECEIVER_IP = "192.168.1.50"
  python app.py
  ```
- Optional: `RECEIVER_PORT=8080`, `RECEIVER_POLL_INTERVAL=5` (seconds).

No MODE switch—this folder is receiver-only.
