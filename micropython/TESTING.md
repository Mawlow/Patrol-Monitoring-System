# Component testing (CLI)

Use these scripts in **Thonny** to check that all hardware is wired correctly. All output goes to the Thonny shell (CLI).

---

## Patrol device (sender board)

**File:** `test_components.py`

**Tests:** LoRa init, GPS (UART data), emergency button, LED blink, buzzer (if configured), SIM800L (AT response).

**How to run:**

1. Connect the **sender** ESP32 (LoRa + GPS + button, etc.).
2. In Thonny: open the **`esp32_sender`** folder and open **`test_components.py`**.
3. Upload to the device: **config.py**, **test_components.py**, **lora_sx127x.py** (from the same folder).
4. Click **Run (F5)**.

**Example output:**

```
==================================================
Patrol device component test
==================================================

--- LoRa SX127x ---
  [OK]  LoRa init (NSS=5 RST=14 DIO0=4)

--- GPS (UART2) ---
  [OK]  GPS: 12 lines, 8 NMEA (RX=16 TX=17)

--- Emergency button ---
  [OK]  Button GPIO 15: released (HIGH) - wire button to GND to test press

--- LED ---
  [OK]  LED GPIO 4: blinked

--- Buzzer ---
  [SKIP] Buzzer not configured (set BUZZER_PIN in config)

--- SIM800L (GSM) ---
  [OK]  SIM800L AT OK (TX=25 RX=26)

==================================================
Summary: 5 OK, 0 FAIL, 1 SKIP
==================================================
```

---

## Patrol device – continuous sensor readout (`test_sensors.py`)

**File:** `esp32_sender/test_sensors.py`

**Behaviour:** Same structure as a console-only sensor test: prints GPS fix/lat/lon, button state, LoRa status every 2 s. When you **hold the button 2–3 s** it prints **`>>> EMERGENCY TRIGGERED! <<<`** with GPS coords and blinks LED / beeps buzzer (no LoRa send in this test). Use it to confirm wiring and that the long-press trigger works.

**Upload:** `config.py`, `test_sensors.py`, `lora_sx127x.py`, `gps_parse.py`. Run **test_sensors.py** in Thonny. Pins match main (LoRa DIO0=4, LED=2, Button=15, GPS TX=17 RX=16).

---

## Gateway (receiver board)

**File:** `test_gateway.py`

**Tests:** LoRa init + receive mode, WiFi connection.

**How to run:**

1. Connect the **receiver** ESP32 (LoRa only).
2. In Thonny: open the **`esp32_receiver`** folder and open **`test_gateway.py`**.
3. Set `WIFI_SSID` and `WIFI_PASS` in **config.py** (same folder), then upload: **config.py**, **test_gateway.py**, **lora_sx127x.py**.
4. Click **Run (F5)**.

**Example output:**

```
==================================================
Gateway (receiver) component test
==================================================

--- LoRa SX127x ---
  [OK]  LoRa init + RX mode (NSS=5 RST=14 DIO0=4)

--- WiFi ---
  Connecting... done.
  [OK]  WiFi connected to YourNetwork

==================================================
Summary: 2 OK, 0 FAIL
==================================================
```

---

## Troubleshooting

- **LoRa FAIL:** Check NSS, RST, DIO0, SPI (SCK/MISO/MOSI), 3.3V and GND. See **WIRING.md**.
- **GPS FAIL (no data):** GPS TX must go to ESP32 RX (config `GPS_RX_PIN`). Ensure 3.3V and GND. Give the module a few seconds; outdoors or near a window helps for a fix.
- **Button:** Script reports “released” when the pin reads HIGH (pull-up). Press the button (short to GND) to see “PRESSED”.
- **SIM800L FAIL:** Use 3.7–4.2 V for SIM800L (not 3.3 V). Check SIM800L TX → ESP32 RX and SIM800L RX → ESP32 TX. Insert SIM and antenna.
- **WiFi FAIL:** Set `WIFI_SSID` and `WIFI_PASS` in `config.py`; avoid leaving the default placeholder.
