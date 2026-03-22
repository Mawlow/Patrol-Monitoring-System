# Gateway component test - run in Thonny on this board (receiver).
# Tests: LoRa init + RX mode, WiFi. Then listens for LoRa alerts from sender; prints when alert received.
# Upload: config.py, test_gateway.py, lora_sx127x.py.
# IMPORTANT: Upload this file to the ESP32, then run FROM THE DEVICE (not Run from local).
# WiFi uses network.WLAN (same as Guardian Helmet).

import time
import machine

try:
    import config
except ImportError:
    print("FAIL: No config.py. Upload config.py first.")
    raise

RESULTS = []


def ok(msg):
    RESULTS.append(("OK", msg))
    print("  [OK] ", msg)


def fail(msg):
    RESULTS.append(("FAIL", msg))
    print("  [FAIL]", msg)


def test_lora():
    """Init LoRa in RX mode. Returns lora instance or None."""
    print("\n--- LoRa SX127x ---")
    try:
        import lora_sx127x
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
        lora.set_sync_word(config.LORA_SYNC_WORD)
        lora.set_modem_config(
            sf=getattr(config, "LORA_SF", 10),
            bw_khz=getattr(config, "LORA_BW_KHZ", 125),
            coding_rate=getattr(config, "LORA_CODING_RATE", 8),
        )
        lora.begin_receive()
        ok("LoRa init + RX (NSS=%s RST=%s DIO0=%s SCK/MISO/MOSI=%s/%s/%s)" % (
            config.LORA_SS_PIN, config.LORA_RST_PIN, config.LORA_DIO0_PIN,
            getattr(config, "LORA_SCK_PIN", 18), getattr(config, "LORA_MISO_PIN", 19), getattr(config, "LORA_MOSI_PIN", 23)))
        return lora
    except Exception as e:
        fail("LoRa: %s" % e)
        return None


def connect_wifi_test():
    """Connect to WiFi using network module (same as Guardian Helmet)."""
    import network
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)
    if not wlan.isconnected():
        wlan.connect(getattr(config, "WIFI_SSID", ""), getattr(config, "WIFI_PASS", ""))
        for _ in range(30):
            if wlan.isconnected():
                break
            time.sleep(0.5)
    return wlan.isconnected()


def test_wifi():
    print("\n--- WiFi ---")
    try:
        ssid = getattr(config, "WIFI_SSID", "")
        password = getattr(config, "WIFI_PASS", "")
        if not ssid or ssid == "YOUR_WIFI_SSID":
            fail("WiFi: set WIFI_SSID and WIFI_PASS in config.py")
            return
        if connect_wifi_test():
            ok("WiFi connected to %s" % ssid)
        else:
            fail("WiFi: connection timeout (check SSID/password)")
    except Exception as e:
        fail("WiFi: %s" % e)


def parse_alert_payload(payload):
    """Parse device_id,lat,lon,alert_type. Returns (device_id, lat, lon, alert_type) or None."""
    try:
        s = payload.decode("utf-8").strip()
    except Exception:
        return None
    parts = s.split(",")
    if len(parts) < 4:
        return None
    try:
        lat = float(parts[1])
        lon = float(parts[2])
    except ValueError:
        return None
    return (parts[0].strip(), lat, lon, parts[3].strip() if len(parts) > 3 else "patrol_emergency")


def main():
    print("=" * 50)
    print("Gateway (receiver) component test")
    print("=" * 50)

    lora = test_lora()
    test_wifi()

    print("\n" + "=" * 50)
    oks = sum(1 for r, _ in RESULTS if r == "OK")
    fails = sum(1 for r, _ in RESULTS if r == "FAIL")
    print("Summary: %d OK, %d FAIL" % (oks, fails))
    print("=" * 50)

    if lora is not None:
        print("\nListening for LoRa alerts from sender (press Ctrl+C to stop)...")
        print("  When sender button is long-pressed, alert will appear below.")
        print("-" * 50)
        while True:
            pkt = lora.recv_packet()
            if pkt:
                parsed = parse_alert_payload(pkt)
                if parsed:
                    device_id, lat, lon, alert_type = parsed
                    print(">>> Alert received: %s  Lat=%.6f  Lon=%.6f  type=%s" % (device_id, lat, lon, alert_type))
                else:
                    print(">>> LoRa received (raw): %s" % pkt)
            time.sleep_ms(50)


if __name__ == "__main__":
    main()
