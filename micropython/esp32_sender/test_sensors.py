# test_sensors.py - Console-only test for LoRa, GPS, Button, LED, Buzzer, SIM800L
# Run in Thonny; same pins as main: LoRa NSS=5 RST=14 DIO0=4 | GPS TX=17 RX=16 | Button=15 | LED=2 (built-in)
# When button held 2-3 sec: prints "EMERGENCY TRIGGERED!", sends alert over LoRa to receiver, LED/buzzer feedback.

import time
import machine

try:
    import config
except ImportError:
    config = None

# Same pins as main project (from config or fallback)
LORA_SS = 5
LORA_RST = 14
LORA_DIO0 = 4   # LoRa DIO0 (GPIO 2 = LED only)
GPS_TX = 17   # ESP32 TX -> GPS RX
GPS_RX = 16   # ESP32 RX <- GPS TX
BUTTON_PIN = 15
LED_PIN = 2   # Built-in LED (GPIO 4 = LoRa DIO0, not for LED)
BUZZER_PIN = None   # set to int (e.g. 13) if you have buzzer
SIM800L_TX = 25
SIM800L_RX = 26

# Emergency trigger (same as main.py)
LONG_PRESS_MS = 2500
DEVICE_ID = "patrol_01"
ALERT_TYPE = "patrol_emergency"


def _led_blink(pin_num, active_low, times=3, on_ms=200, off_ms=150):
    """Re-create LED pin as OUTPUT and blink."""
    try:
        p = machine.Pin(pin_num, machine.Pin.OUT, value=0)
        for _ in range(times):
            if active_low:
                p.off()
            else:
                p.on()
            time.sleep_ms(on_ms)
            if active_low:
                p.on()
            else:
                p.off()
            time.sleep_ms(off_ms)
        # Try opposite polarity (in case config is wrong for this board)
        for _ in range(times):
            if active_low:
                p.on()
            else:
                p.off()
            time.sleep_ms(on_ms)
            if active_low:
                p.off()
            else:
                p.on()
            time.sleep_ms(off_ms)
    except Exception as e:
        print("LED blink error:", e)


def main():
    # Use config if available, else use module-level pins
    if config:
        LORA_SS = config.LORA_SS_PIN
        LORA_RST = config.LORA_RST_PIN
        LORA_DIO0 = config.LORA_DIO0_PIN
        GPS_TX = config.GPS_TX_PIN
        GPS_RX = config.GPS_RX_PIN
        BUTTON_PIN = config.BUTTON_PIN
        LED_PIN = config.LED_PIN
        BUZZER_PIN = getattr(config, "BUZZER_PIN", None)
        SIM800L_TX = config.SIM800L_TX_PIN
        SIM800L_RX = config.SIM800L_RX_PIN
        LONG_PRESS_MS = config.LONG_PRESS_MS
        DEVICE_ID = getattr(config, "DEVICE_ID", "patrol_01")
        ALERT_TYPE = getattr(config, "ALERT_TYPE", "patrol_emergency")

    print("Patrol Sender - Sensor test (console only)")
    print("Pins: LoRa NSS=%d RST=%d DIO0=%d | GPS TX=%d RX=%d | Button=%d | LED=%d" % (
        LORA_SS, LORA_RST, LORA_DIO0, GPS_TX, GPS_RX, BUTTON_PIN, LED_PIN))
    if BUZZER_PIN is not None:
        print("       Buzzer=%d | SIM800L TX=%d RX=%d" % (BUZZER_PIN, SIM800L_TX, SIM800L_RX))
    else:
        print("       Buzzer=off | SIM800L TX=%d RX=%d" % (SIM800L_TX, SIM800L_RX))
    print("-" * 50)

    # LoRa
    lora = None
    try:
        import lora_sx127x
        lora = lora_sx127x.SX127x(
            nss_pin=LORA_SS,
            rst_pin=LORA_RST,
            dio0_pin=LORA_DIO0,
            freq_mhz=getattr(config, "LORA_FREQ_MHZ", 433) if config else 433,
        )
        lora.begin()
        lora.set_sync_word(getattr(config, "LORA_SYNC_WORD", 0x12) if config else 0x12)
        if config:
            lora.set_modem_config(
                sf=getattr(config, "LORA_SF", 10),
                bw_khz=getattr(config, "LORA_BW_KHZ", 125),
                coding_rate=getattr(config, "LORA_CODING_RATE", 8),
            )
            lora.set_tx_power(getattr(config, "LORA_TX_POWER_DBM", 17))
        print("LoRa    | OK (NSS=%d RST=%d DIO0=%d)" % (LORA_SS, LORA_RST, LORA_DIO0))
    except Exception as e:
        print("LoRa    | init failed:", e)

    # GPS
    gps_uart = None
    try:
        gps_uart = machine.UART(2, baudrate=9600, tx=GPS_TX, rx=GPS_RX)
        print("GPS     | OK (TX=%d RX=%d)" % (GPS_TX, GPS_RX))
    except Exception as e:
        print("GPS     | init failed:", e)

    # Button
    button = None
    try:
        button = machine.Pin(BUTTON_PIN, machine.Pin.IN, machine.Pin.PULL_UP)
        print("Button  | OK (GPIO %d, active LOW)" % BUTTON_PIN)
    except Exception as e:
        print("Button  | init failed:", e)

    # LED
    led = None
    try:
        led = machine.Pin(LED_PIN, machine.Pin.OUT, value=0)
        led_active_low = getattr(config, "LED_ACTIVE_LOW", False) if config else False
        print("LED     | OK (GPIO %d, active_low=%s)" % (LED_PIN, led_active_low))
    except Exception as e:
        print("LED     | init failed:", e)

    # Buzzer
    buzzer = None
    if BUZZER_PIN is not None:
        try:
            buzzer = machine.Pin(BUZZER_PIN, machine.Pin.OUT, value=0)
            print("Buzzer  | OK (GPIO %d)" % BUZZER_PIN)
        except Exception as e:
            print("Buzzer  | init failed:", e)
    else:
        print("Buzzer  | not configured")

    # SIM800L
    sim800l_ok = False
    try:
        uart1 = machine.UART(1, baudrate=9600, tx=SIM800L_TX, rx=SIM800L_RX)
        uart1.write("AT\r\n")
        time.sleep_ms(500)
        t_end = time.ticks_add(time.ticks_ms(), 2000)
        while time.ticks_diff(t_end, time.ticks_ms()) > 0:
            if uart1.any():
                r = uart1.read().decode("ascii", "ignore")
                if "OK" in r:
                    sim800l_ok = True
                    break
            time.sleep_ms(100)
        if sim800l_ok:
            print("SIM800L | OK (TX=%d RX=%d)" % (SIM800L_TX, SIM800L_RX))
        else:
            print("SIM800L | no AT OK (check power 3.7-4.2V and wiring)")
    except Exception as e:
        print("SIM800L | init failed:", e)

    led_active_low = getattr(config, "LED_ACTIVE_LOW", False) if config else False
    print("Threshold: button hold >= %d ms to trigger" % LONG_PRESS_MS)
    print("-" * 50)
    # LED test at startup (re-creates pin, tries both polarities)
    print("LED blink test (GPIO %d)..." % LED_PIN)
    _led_blink(LED_PIN, led_active_low, times=2, on_ms=250, off_ms=200)
    print("Reading... (Ctrl+C to stop)\n")

    # GPS line buffer (same as main)
    line_buf = b""
    lat, lon = 0.0, 0.0
    button_pressed_at = 0
    button_was_down = False
    triggered_this_press = False

    try:
        import gps_parse
    except ImportError:
        gps_parse = None

    while True:
        # GPS
        if gps_uart and gps_parse:
            while gps_uart.any():
                b = gps_uart.read(1)
                if b is None:
                    break
                if b == b"\n" or b == b"\r":
                    if line_buf:
                        la, lo = gps_parse.parse_nmea_line(line_buf)
                        if la is not None and lo is not None:
                            lat, lon = la, lo
                        line_buf = b""
                else:
                    line_buf += b
                    if len(line_buf) > 128:
                        line_buf = line_buf[-80:]

            if lat != 0.0 or lon != 0.0:
                print("GPS     | Fix=YES  Lat=%.6f  Lon=%.6f" % (lat, lon))
            else:
                print("GPS     | Fix=NO   (waiting for satellites)")
        else:
            print("GPS     | not available")

        # Button
        button_down = False
        if button is not None:
            button_down = not button.value()  # active LOW
            if button_down:
                if not button_was_down:
                    button_pressed_at = time.ticks_ms()
                    triggered_this_press = False
                button_was_down = True
                hold_ms = time.ticks_diff(time.ticks_ms(), button_pressed_at)
                if hold_ms >= LONG_PRESS_MS and not triggered_this_press:
                    triggered_this_press = True
                    print("")
                    print(">>> EMERGENCY TRIGGERED! <<<")
                    print("    Button held %d ms" % hold_ms)
                    print("    GPS: Lat=%.6f  Lon=%.6f" % (lat, lon))
                    # Send alert: LoRa first, WiFi fallback if LoRa fails
                    payload = "%s,%.6f,%.6f,%s" % (DEVICE_ID, lat, lon, ALERT_TYPE)
                    lora_ok = False
                    if lora is not None:
                        lora_ok = lora.send(payload)
                        if lora_ok:
                            print("    LoRa sent to receiver: %s" % payload)
                        else:
                            print("    LoRa send failed")
                    if not lora_ok:
                        flask_url = getattr(config, "FLASK_URL", None) if config else None
                        if flask_url:
                            print("    Trying WiFi fallback...")
                            try:
                                import network, socket as _sock
                                _wlan = network.WLAN(network.STA_IF)
                                _wlan.active(True)
                                _ssid = getattr(config, "WIFI_SSID", "") if config else ""
                                _pwd = getattr(config, "WIFI_PASS", "") if config else ""
                                if not _wlan.isconnected() and _ssid:
                                    _wlan.connect(_ssid, _pwd)
                                    for _ in range(32):
                                        if _wlan.isconnected():
                                            break
                                        time.sleep_ms(250)
                                if _wlan.isconnected():
                                    _body = '{"device_id":"%s","latitude":%.6f,"longitude":%.6f,"alert_type":"%s"}' % (DEVICE_ID, lat, lon, ALERT_TYPE)
                                    _rest = flask_url[7:] if flask_url.startswith("http://") else flask_url
                                    _sl = _rest.find("/")
                                    _path = _rest[_sl:] if _sl >= 0 else "/"
                                    _host = _rest[:_sl] if _sl >= 0 else _rest
                                    _port = 80
                                    if ":" in _host:
                                        _hp = _host.split(":")
                                        _host = _hp[0]
                                        _port = int(_hp[1])
                                    _s = _sock.socket()
                                    _s.settimeout(8)
                                    _s.connect((_host, _port))
                                    _req = "POST %s HTTP/1.0\r\nHost: %s\r\nContent-Type: application/json\r\nContent-Length: %d\r\n\r\n%s" % (_path, _host, len(_body), _body)
                                    _s.send(_req.encode())
                                    _resp = _s.recv(256)
                                    _s.close()
                                    print("    WiFi fallback sent to Flask")
                                else:
                                    print("    WiFi connect failed")
                            except Exception as _e:
                                print("    WiFi fallback error:", _e)
                    # LED: re-create pin and blink (tries both polarities)
                    _led_blink(LED_PIN, led_active_low)
                    if buzzer is not None:
                        for _ in range(3):
                            buzzer.on()
                            time.sleep_ms(100)
                            buzzer.off()
                            time.sleep_ms(80)
                    print("")
                print("Button  | PRESSED (hold %d ms)" % hold_ms)
            else:
                button_was_down = False
                print("Button  | released")
        else:
            print("Button  | not available")

        # LoRa: sends to receiver on long-press
        if lora is not None:
            print("LoRa    | ready (sends to receiver on button long-press)")

        print("-" * 50)
        time.sleep_ms(2000)


if __name__ == "__main__":
    main()
