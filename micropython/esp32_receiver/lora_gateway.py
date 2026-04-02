# LoRa gateway: receive packets, buffer them, serve GET /api/alerts (Flask connects to receiver IP)
import time
import machine
import socket
import config
try:
    import json
except ImportError:
    import ujson as json
import lora_sx127x

try:
    import urequests as requests
except ImportError:
    requests = None

# Buffer of recent alerts (Flask polls this via GET http://RECEIVER_IP:8080/api/alerts)
ALERTS_BUFFER = []
ALERTS_BUFFER_MAX = 100

# WiFi: same pattern as Guardian Helmet (network.WLAN)
import network
wlan = network.WLAN(network.STA_IF)
lora = lora_sx127x.SX127x(
    nss_pin=config.LORA_SS_PIN,
    rst_pin=config.LORA_RST_PIN,
    dio0_pin=config.LORA_DIO0_PIN,
    freq_mhz=config.LORA_FREQ_MHZ,
    sck_pin=getattr(config, "LORA_SCK_PIN", 18),
    miso_pin=getattr(config, "LORA_MISO_PIN", 19),
    mosi_pin=getattr(config, "LORA_MOSI_PIN", 23),
)
lora.begin()
_ver = lora.read_chip_version()
print("LoRa chip version: 0x%02X (expect 0x12 for SX1276/77/78/79)" % _ver)
if _ver != 0x12:
    print("WARNING: Unexpected LoRa version. Check NSS/SCK/MISO/MOSI/RST wiring, 3.3V/GND, and module type.")
lora.set_sync_word(config.LORA_SYNC_WORD)
lora.set_modem_config(
    sf=getattr(config, "LORA_SF", 10),
    bw_khz=getattr(config, "LORA_BW_KHZ", 125),
    coding_rate=getattr(config, "LORA_CODING_RATE", 8),
)
lora.begin_receive()


def connect_wifi():
    """Connect to WiFi using network module (same as Guardian Helmet)."""
    ssid = getattr(config, "WIFI_SSID", None) or ""
    if not ssid:
        print("WiFi: WIFI_SSID is empty in config.py — set your router SSID.")
        return False
    wlan.active(True)
    if wlan.isconnected():
        return True
    print("WiFi: connecting to SSID %r ..." % (ssid,))
    wlan.connect(config.WIFI_SSID, config.WIFI_PASS)
    # Up to ~25s — routers/DHCP can be slow on first connect
    for i in range(50):
        if wlan.isconnected():
            print("WiFi: connected.")
            return True
        time.sleep(0.5)
        if (i + 1) % 10 == 0:
            print("WiFi: still waiting... (%d s)" % ((i + 1) // 2))
    # ESP32: STAT_IDLE=1000, CONNECTING=1001, GOT_IP=1010, WRONG_PASSWORD=202, NO_AP_FOUND=201
    try:
        st = wlan.status()
        print("WiFi: failed. wlan.status() =", st, "(202=wrong password, 201=AP not found)")
    except Exception:
        print("WiFi: failed (could not read status).")
    return False


def _post_socket(host, port, path, body):
    """Fallback HTTP POST using socket (no urequests needed)."""
    s = socket.socket()
    s.settimeout(10)
    try:
        s.connect((host, port))
        req = (
            "POST %s HTTP/1.0\r\n"
            "Host: %s\r\n"
            "Content-Type: application/json\r\n"
            "Content-Length: %d\r\n\r\n%s"
        ) % (path, host, len(body), body)
        s.send(req.encode())
        resp = s.recv(512).decode()
        s.close()
        code = 0
        if " " in resp:
            code = int(resp.split(" ")[1].split(" ")[0])
        print("POST", code, resp[:80])
        return 200 <= code < 300
    except Exception as e:
        print("POST error:", e)
        return False


def _append_alert(device_id, latitude, longitude, alert_type):
    global ALERTS_BUFFER
    # Skip duplicate: same device and same location as last alert (same LoRa packet received twice)
    try:
        rlat = round(latitude, 5)
        rlon = round(longitude, 5)
        if ALERTS_BUFFER:
            last = ALERTS_BUFFER[-1]
            if (last.get("device_id") == device_id and
                    round(last.get("latitude"), 5) == rlat and
                    round(last.get("longitude"), 5) == rlon):
                return
    except Exception:
        pass
    ALERTS_BUFFER.append({
        "device_id": device_id,
        "latitude": latitude,
        "longitude": longitude,
        "alert_type": alert_type or "patrol_emergency",
    })
    if len(ALERTS_BUFFER) > ALERTS_BUFFER_MAX:
        ALERTS_BUFFER = ALERTS_BUFFER[-ALERTS_BUFFER_MAX:]


def post_alert(device_id, latitude, longitude, alert_type):
    _append_alert(device_id, latitude, longitude, alert_type)
    url = getattr(config, "SERVER_URL", None)
    if not url:
        return True
    body = '{"device_id":"%s","latitude":%s,"longitude":%s,"alert_type":"%s"}' % (
        device_id,
        latitude,
        longitude,
        alert_type or "patrol_emergency",
    )
    if requests:
        try:
            r = requests.post(url, data=body, headers={"Content-Type": "application/json"})
            print("POST", r.status_code, r.text)
            r.close()
            return 200 <= r.status_code < 300
        except Exception as e:
            print("POST error:", e)
    url = url.replace("http://", "").replace("https://", "")
    if "/" in url:
        host_port, path = url.split("/", 1)
        path = "/" + path
    else:
        host_port, path = url, "/"
    if ":" in host_port:
        host, port = host_port.split(":", 1)
        port = int(port)
    else:
        host, port = host_port, 80
    return _post_socket(host, port, path, body)


def _safe_float(s):
    """Extract a float from a string; allow only digits, dot, minus (handles LoRa noise)."""
    if not s:
        return None
    s = "".join(c for c in str(s).strip() if c in "0123456789.-")
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _scan_bytes_for_two_floats(payload):
    """Scan raw bytes for two floats with decimal. Return (lat, lon) or (None, None). Avoids decode/float issues on some MicroPython ports."""
    DOT = 0x2e
    def is_digit(b):
        return 0x30 <= b <= 0x39
    def has_dot(b):
        for bi in range(len(b)):
            if b[bi] == DOT:
                return True
        return False
    def bytes_to_float(b):
        # Build string and parse manually to avoid float(str) issues on some ports
        s = ""
        for bi in range(len(b)):
            s += chr(b[bi])
        # Parse "123.456" -> 123.456 without using float(s)
        neg = 1
        i = 0
        if len(s) > 0 and s[0] == "-":
            neg = -1
            i = 1
        whole = 0
        while i < len(s) and s[i] != ".":
            if s[i] >= "0" and s[i] <= "9":
                whole = whole * 10 + (ord(s[i]) - 48)
            i += 1
        if i < len(s) and s[i] == ".":
            i += 1
        frac = 0
        div = 1
        while i < len(s):
            if s[i] >= "0" and s[i] <= "9":
                frac = frac * 10 + (ord(s[i]) - 48)
                div *= 10
            i += 1
        # Force float division so fractional part is not truncated (e.g. on some MicroPython ports)
        return neg * (whole + (frac * 1.0 / div))
    def parse_float_run(start):
        i = start
        buf = bytearray()
        while i < len(payload):
            b = payload[i]
            if 0x30 <= b <= 0x39 or b == DOT or b == 0x2d:
                buf.append(b)
                i += 1
            else:
                break
        if len(buf) < 4 or not has_dot(buf):
            return None, start + 1
        try:
            return bytes_to_float(buf), i
        except Exception:
            return None, start + 1
    i = 0
    while i < len(payload) - 4:
        if not (is_digit(payload[i]) or payload[i] == 0x2d):
            i += 1
            continue
        lat, j = parse_float_run(i)
        if lat is None or j >= len(payload):
            i += 1
            continue
        while j < len(payload) and not is_digit(payload[j]) and payload[j] != 0x2d:
            j += 1
        if j >= len(payload):
            i += 1
            continue
        lon, k = parse_float_run(j)
        if lon is not None and -90 <= lat <= 90 and -180 <= lon <= 180:
            if abs(lat) >= 1.0 and abs(lon) >= 1.0:
                return (lat, lon)
        i += 1
    return (None, None)


def process_payload(payload):
    if payload is None or len(payload) == 0:
        print("Bad payload (empty)")
        return
    lat, lon = None, None
    s = None
    try:
        s = payload.decode("latin-1")
    except Exception:
        pass
    device_id = "patrol_01"
    alert_type = "patrol_emergency"
    if s is not None:
        s_clean = "".join(c for c in s if ord(c) >= 32 and ord(c) < 127 or c in "\r\n\t")
        parts = s_clean.strip().split(",")
        # Payload format: device_id, lat, lon, alert_type
        if len(parts) >= 4:
            device_id = parts[0].strip() or device_id
            alert_type = parts[3].strip() or alert_type
        for i in range(len(parts) - 1):
            a, b = _safe_float(parts[i]), _safe_float(parts[i + 1])
            if a is None or b is None:
                continue
            if "." not in parts[i] or "." not in parts[i + 1]:
                continue
            if abs(a) < 1.0 or abs(b) < 1.0:
                continue
            if -90 <= a <= 90 and -180 <= b <= 180:
                lat, lon = a, b
                break
    if lat is None or lon is None:
        lat, lon = _scan_bytes_for_two_floats(payload)
    if lat is None or lon is None:
        print("Bad payload (no lat,lon) raw:", repr(payload)[:80])
        return
    print("LoRa received:", device_id, lat, lon, alert_type)
    post_alert(device_id, lat, lon, alert_type)


def _handle_http_client(conn):
    """Serve GET /api/alerts with JSON buffer. Flask polls this."""
    try:
        conn.settimeout(2)
        data = conn.recv(256)
        if data and b"GET /api/alerts" in data:
            body = json.dumps({"alerts": ALERTS_BUFFER})
            resp = (
                "HTTP/1.0 200 OK\r\n"
                "Content-Type: application/json\r\n"
                "Content-Length: %d\r\n\r\n%s" % (len(body), body)
            )
            conn.send(resp.encode())
        conn.close()
    except Exception as e:
        try:
            conn.close()
        except Exception:
            pass


def run():
    print("Patrol receiver (LoRa gateway) starting...")
    if not connect_wifi():
        print("")
        print(">>> No IP to show — fix WiFi first, then restart. <<<")
        print("    Check WIFI_SSID / WIFI_PASS in config.py (same network as the PC).")
        print("    Thonny: enable the Shell / serial at 115200 baud to see these messages.")
        return
    # Put this IP in the Flask web app: Dashboard -> Settings -> Receiver IP
    ip = wlan.ifconfig()[0]
    print("")
    print(">>> RECEIVER IP: %s <<<" % ip)
    print("    Web app: open Settings and paste this IP as Receiver IP (port %s)." % getattr(config, "HTTP_SERVER_PORT", 8080))
    print("    Or set env RECEIVER_IP on the PC if you do not use Settings.")
    print("")
    port = getattr(config, "HTTP_SERVER_PORT", 8080)
    server = socket.socket()
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind(("0.0.0.0", port))
    server.listen(2)
    server.settimeout(0)
    print("Mode: LORA GATEWAY. Serving GET /api/alerts on port %d. Flask connects here." % port)
    print("--- All system components running ---")
    while True:
        try:
            conn, addr = server.accept()
            _handle_http_client(conn)
        except OSError:
            pass
        pkt = lora.recv_packet()
        if pkt:
            process_payload(pkt)
        time.sleep_ms(10)
