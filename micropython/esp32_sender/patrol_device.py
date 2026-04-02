# Patrol device: GPS + LoRa + emergency button (MicroPython)
# Matches circuit: Emergency Button + GPS NEO-6M + ESP32 DevKit -> LoRa SX1278 -> Gateway -> API -> Web Portal
# Fallback: if LoRa send fails and WiFi/FLASK_URL is configured, POST alert directly to Flask over WiFi.
import math
import time
import machine
import socket
import config
import gps_parse
import lora_sx127x
import network

# GPS UART (ESP32 UART2: TX=17, RX=16)
gps_uart = machine.UART(2, baudrate=9600, tx=config.GPS_TX_PIN, rx=config.GPS_RX_PIN)
button = machine.Pin(config.BUTTON_PIN, machine.Pin.IN, machine.Pin.PULL_UP)
buzzer = machine.Pin(config.BUZZER_PIN, machine.Pin.OUT, value=0) if getattr(config, "BUZZER_PIN", None) is not None else None

lora = lora_sx127x.SX127x(
    nss_pin=config.LORA_SS_PIN,
    rst_pin=config.LORA_RST_PIN,
    dio0_pin=config.LORA_DIO0_PIN,
    freq_mhz=config.LORA_FREQ_MHZ,
)
lora.begin()
lora.set_sync_word(config.LORA_SYNC_WORD)
lora.set_modem_config(
    sf=getattr(config, "LORA_SF", 10),
    bw_khz=getattr(config, "LORA_BW_KHZ", 125),
    coding_rate=getattr(config, "LORA_CODING_RATE", 8),
)
lora.set_tx_power(getattr(config, "LORA_TX_POWER_DBM", 17))

wlan = network.WLAN(network.STA_IF)

lat, lon = 0.0, 0.0
button_pressed_at = 0
button_was_down = False
sent_this_press = False
line_buf = b""
_last_track_attempt_ms = 0
_last_track_success_ms = 0
_last_sent_lat = None
_last_sent_lon = None


def _haversine_m(a_lat, a_lon, b_lat, b_lon):
    """Great-circle distance in meters (WGS84 sphere)."""
    if a_lat == b_lat and a_lon == b_lon:
        return 0.0
    r = 6371000.0
    p1 = math.radians(a_lat)
    p2 = math.radians(b_lat)
    dp = math.radians(b_lat - a_lat)
    dl = math.radians(b_lon - a_lon)
    x = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(min(1.0, math.sqrt(x)))


def _wifi_connect(timeout_ms=8000):
    """Connect to WiFi (for fallback). Returns True if connected."""
    ssid = getattr(config, "WIFI_SSID", None)
    pwd = getattr(config, "WIFI_PASS", "")
    if not ssid:
        return False
    if wlan.isconnected():
        return True
    wlan.active(True)
    wlan.connect(ssid, pwd)
    t = time.ticks_ms()
    while time.ticks_diff(time.ticks_ms(), t) < timeout_ms:
        if wlan.isconnected():
            print("WiFi connected:", wlan.ifconfig()[0])
            return True
        time.sleep_ms(250)
    print("WiFi connect timeout")
    return False


def _wifi_post_alert():
    """POST alert JSON to Flask /api/emergency over WiFi. Returns True on success."""
    url = getattr(config, "FLASK_URL", None)
    if not url:
        return False
    if not _wifi_connect():
        return False
    body = '{"device_id":"%s","latitude":%.6f,"longitude":%.6f,"alert_type":"%s"}' % (
        config.DEVICE_ID, lat, lon, config.ALERT_TYPE
    )
    try:
        # Parse host, port, path from URL like http://192.168.1.100:5000/api/emergency
        rest = url
        if rest.startswith("http://"):
            rest = rest[7:]
        path = "/"
        sl = rest.find("/")
        if sl >= 0:
            path = rest[sl:]
            rest = rest[:sl]
        host = rest
        port = 80
        if ":" in host:
            parts = host.split(":")
            host = parts[0]
            port = int(parts[1])
        s = socket.socket()
        s.settimeout(8)
        s.connect((host, port))
        req = (
            "POST %s HTTP/1.0\r\n"
            "Host: %s\r\n"
            "Content-Type: application/json\r\n"
            "Content-Length: %d\r\n\r\n%s"
        ) % (path, host, len(body), body)
        s.send(req.encode())
        resp = s.recv(256)
        s.close()
        resp_str = resp.decode() if resp else ""
        code = 0
        if " " in resp_str:
            try:
                code = int(resp_str.split(" ")[1])
            except Exception:
                pass
        ok = 200 <= code < 300
        print("WiFi POST %s -> %d %s" % (url, code, "OK" if ok else "FAIL"))
        return ok
    except Exception as e:
        print("WiFi POST error:", e)
        return False


def _send_tracking_ping():
    """Send current GPS position to Flask /api/track over WiFi for live map tracking.

    Sends on a fixed interval when mostly stationary, and sooner when the device has moved
    enough (see TRACKING_MOVE_METERS / TRACKING_MIN_INTERVAL_SEC in config).
    """
    global _last_track_attempt_ms, _last_track_success_ms, _last_sent_lat, _last_sent_lon
    interval = getattr(config, "TRACKING_INTERVAL_SEC", 0)
    if not interval or interval <= 0:
        return
    min_iv = getattr(config, "TRACKING_MIN_INTERVAL_SEC", 3)
    move_m = getattr(config, "TRACKING_MOVE_METERS", 18)
    if min_iv <= 0:
        min_iv = 3
    # Need a valid GPS fix (skip 0,0) before counting interval — avoids wasting the timer before fix
    if lat == 0.0 and lon == 0.0:
        return
    track_url = getattr(config, "TRACK_URL", None)
    if not track_url:
        flask_url = getattr(config, "FLASK_URL", None)
        if not flask_url:
            return
        base = flask_url
        sl = base.rfind("/api/")
        if sl >= 0:
            base = base[:sl]
        track_url = base + "/api/track"
    now = time.ticks_ms()
    # Avoid stacking HTTP attempts if the loop is fast
    if _last_track_attempt_ms and time.ticks_diff(now, _last_track_attempt_ms) < 1500:
        return
    elapsed_succ = time.ticks_diff(now, _last_track_success_ms)
    if _last_track_success_ms == 0:
        elapsed_succ = interval * 1000 + 1
    dist = 0.0
    if _last_sent_lat is not None and _last_sent_lon is not None:
        dist = _haversine_m(lat, lon, _last_sent_lat, _last_sent_lon)
    should_periodic = elapsed_succ >= interval * 1000
    should_move = (
        _last_sent_lat is not None
        and dist >= move_m
        and elapsed_succ >= min_iv * 1000
    )
    if not should_periodic and not should_move:
        return
    _last_track_attempt_ms = now
    if not _wifi_connect(timeout_ms=6000):
        return
    body = '{"device_id":"%s","latitude":%.6f,"longitude":%.6f}' % (config.DEVICE_ID, lat, lon)
    try:
        rest = track_url
        if rest.startswith("http://"):
            rest = rest[7:]
        path = "/"
        sli = rest.find("/")
        if sli >= 0:
            path = rest[sli:]
            rest = rest[:sli]
        host = rest
        port = 80
        if ":" in host:
            hp = host.split(":")
            host = hp[0]
            port = int(hp[1])
        s = socket.socket()
        s.settimeout(5)
        s.connect((host, port))
        req = "POST %s HTTP/1.0\r\nHost: %s\r\nContent-Type: application/json\r\nContent-Length: %d\r\n\r\n%s" % (path, host, len(body), body)
        s.send(req.encode())
        resp = s.recv(256)
        s.close()
        code = 0
        if resp:
            r = resp.decode() if isinstance(resp, bytes) else str(resp)
            parts = r.split(" ", 2)
            if len(parts) >= 2:
                try:
                    code = int(parts[1])
                except ValueError:
                    pass
        if 200 <= code < 300:
            _last_track_success_ms = now
            _last_sent_lat, _last_sent_lon = lat, lon
            print("Track OK ->", track_url)
        else:
            print("Track HTTP", code, "->", track_url)
    except Exception as e:
        print("Track ping error:", e)


def read_gps():
    global lat, lon, line_buf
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


def _alert_feedback():
    """Visual (LED) + optional audio (buzzer) feedback when alert is sent."""
    p = _led_pin()
    active_low = getattr(config, "LED_ACTIVE_LOW", False)
    if active_low:
        p.off()
    else:
        p.on()
    if buzzer is not None:
        for _ in range(3):
            buzzer.on()
            time.sleep_ms(100)
            buzzer.off()
            time.sleep_ms(80)
    time.sleep_ms(200)
    if active_low:
        p.on()
    else:
        p.off()


def send_emergency():
    global sent_this_press
    payload = "{},{:.6f},{:.6f},{}".format(
        config.DEVICE_ID, lat, lon, config.ALERT_TYPE
    )
    # --- Primary: LoRa ---
    lora_ok = lora.send(payload)
    if lora_ok:
        print("LoRa sent:", payload)
    else:
        print("LoRa send failed")
    # --- Fallback: WiFi direct to Flask ---
    if not lora_ok and getattr(config, "FLASK_URL", None):
        print("Trying WiFi fallback to Flask...")
        if _wifi_post_alert():
            print("Alert delivered via WiFi fallback")
        else:
            print("WiFi fallback also failed")
    # SMS alert to admin via SIM800L (if configured)
    admin_phone = getattr(config, "ADMIN_PHONE", None)
    if admin_phone:
        try:
            import sim800l_sms
            msg = "PATROL ALERT {} at https://www.google.com/maps?q={:.6f},{:.6f}".format(config.DEVICE_ID, lat, lon)
            if sim800l_sms.send_sms(admin_phone, msg, tx_pin=getattr(config, "SIM800L_TX_PIN", 25), rx_pin=getattr(config, "SIM800L_RX_PIN", 26)):
                print("SMS sent to admin")
            else:
                print("SMS send failed")
        except Exception as e:
            print("SMS error:", e)
    _alert_feedback()
    sent_this_press = True


def _led_pin():
    """Re-create LED pin as OUTPUT before blinking."""
    return machine.Pin(config.LED_PIN, machine.Pin.OUT, value=0)


def _led_blink(times=3, on_ms=300, off_ms=300):
    """Blink LED at startup. Tries both polarities so LED lights on any board."""
    p = _led_pin()
    active_low = getattr(config, "LED_ACTIVE_LOW", False)
    # First: blink with configured polarity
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
    # Then: try opposite polarity (in case config is wrong for this board)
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


def run():
    global button_pressed_at, button_was_down, sent_this_press
    print("Mode: PATROL DEVICE (GPS + LoRa + Button)")
    wifi_fb = getattr(config, "FLASK_URL", None)
    if wifi_fb:
        print("WiFi fallback: ON -> %s" % wifi_fb)
    else:
        print("WiFi fallback: OFF (set FLASK_URL in config to enable)")
    print("Hold button 2-3 sec to send emergency over LoRa (WiFi fallback if LoRa fails).")
    print("LED blink (GPIO %d)... if no blink, try LED_ACTIVE_LOW in config" % config.LED_PIN)
    _led_blink(3)
    tracking_on = getattr(config, "TRACKING_INTERVAL_SEC", 0) and getattr(config, "FLASK_URL", None)
    if tracking_on:
        print(
            "Live tracking: ON (max %ds, or after ~%dm move / %ds min via WiFi)"
            % (
                getattr(config, "TRACKING_INTERVAL_SEC", 8),
                getattr(config, "TRACKING_MOVE_METERS", 18),
                getattr(config, "TRACKING_MIN_INTERVAL_SEC", 3),
            )
        )
    else:
        print("Live tracking: OFF (set TRACKING_INTERVAL_SEC + FLASK_URL to enable)")
    print("--- All system components running ---")
    while True:
        read_gps()
        _send_tracking_ping()
        button_down = not button.value()
        if button_down:
            if not button_was_down:
                button_pressed_at = time.ticks_ms()
                sent_this_press = False
            button_was_down = True
            if (
                time.ticks_diff(time.ticks_ms(), button_pressed_at) >= config.LONG_PRESS_MS
                and not sent_this_press
            ):
                send_emergency()
        else:
            button_was_down = False
        time.sleep_ms(20)
