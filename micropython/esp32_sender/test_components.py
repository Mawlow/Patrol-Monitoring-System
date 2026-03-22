# Patrol device component test - run in Thonny on this board (sender).
# Tests: LoRa, GPS, Button, LED, Buzzer, SIM800L. Output to CLI.
# Upload: config.py, test_components.py, lora_sx127x.py (gps_parse not required for this test).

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


def skip(msg):
    RESULTS.append(("SKIP", msg))
    print("  [SKIP]", msg)


def test_lora():
    print("\n--- LoRa SX127x ---")
    try:
        import lora_sx127x
        lora = lora_sx127x.SX127x(
            nss_pin=config.LORA_SS_PIN,
            rst_pin=config.LORA_RST_PIN,
            dio0_pin=config.LORA_DIO0_PIN,
            freq_mhz=config.LORA_FREQ_MHZ,
        )
        lora.begin()
        lora.set_sync_word(config.LORA_SYNC_WORD)
        lora.set_modem_config(sf=getattr(config, "LORA_SF", 10), bw_khz=getattr(config, "LORA_BW_KHZ", 125), coding_rate=getattr(config, "LORA_CODING_RATE", 8))
        lora.set_tx_power(getattr(config, "LORA_TX_POWER_DBM", 17))
        ok("LoRa init (NSS=%s RST=%s DIO0=%s)" % (config.LORA_SS_PIN, config.LORA_RST_PIN, config.LORA_DIO0_PIN))
    except Exception as e:
        fail("LoRa: %s" % e)


def test_gps():
    print("\n--- GPS (UART2) ---")
    try:
        gps_tx = getattr(config, "GPS_TX_PIN", 17)
        gps_rx = getattr(config, "GPS_RX_PIN", 16)
        uart = machine.UART(2, baudrate=9600, tx=gps_tx, rx=gps_rx)
        lines = 0
        nmea = 0
        t_end = time.ticks_add(time.ticks_ms(), 4000)
        while time.ticks_diff(t_end, time.ticks_ms()) > 0:
            if uart.any():
                line = uart.read()
                if line:
                    lines += 1
                    if b"$GP" in line or b"$GN" in line:
                        nmea += 1
            time.sleep_ms(50)
        if lines == 0:
            fail("GPS: no data (check TX/RX wiring: GPS TX -> ESP32 RX%d)" % gps_rx)
        else:
            ok("GPS: %d lines, %d NMEA (RX=%s TX=%s)" % (lines, nmea, gps_rx, gps_tx))
    except Exception as e:
        fail("GPS: %s" % e)


def test_button():
    print("\n--- Emergency button ---")
    try:
        pin = getattr(config, "BUTTON_PIN", 15)
        btn = machine.Pin(pin, machine.Pin.IN, machine.Pin.PULL_UP)
        state = btn.value()
        time.sleep_ms(100)
        state2 = btn.value()
        pressed = not state or not state2
        if pressed:
            ok("Button GPIO %s: PRESSED (LOW)" % pin)
        else:
            ok("Button GPIO %s: released (HIGH) - wire button to GND to test press" % pin)
    except Exception as e:
        fail("Button: %s" % e)


def test_led():
    print("\n--- LED ---")
    try:
        pin = getattr(config, "LED_PIN", 2)
        led = machine.Pin(pin, machine.Pin.OUT, value=0)
        led.on()
        time.sleep_ms(200)
        led.off()
        time.sleep_ms(100)
        ok("LED GPIO %s: blinked" % pin)
    except Exception as e:
        fail("LED: %s" % e)


def test_buzzer():
    print("\n--- Buzzer ---")
    pin = getattr(config, "BUZZER_PIN", None)
    if pin is None:
        skip("Buzzer not configured (set BUZZER_PIN in config)")
        return
    try:
        buzzer = machine.Pin(pin, machine.Pin.OUT, value=0)
        buzzer.on()
        time.sleep_ms(100)
        buzzer.off()
        ok("Buzzer GPIO %s: beep" % pin)
    except Exception as e:
        fail("Buzzer: %s" % e)


def test_sim800l():
    print("\n--- SIM800L (GSM) ---")
    try:
        tx = getattr(config, "SIM800L_TX_PIN", 25)
        rx = getattr(config, "SIM800L_RX_PIN", 26)
        uart = machine.UART(1, baudrate=9600, tx=tx, rx=rx)
        uart.write("AT\r\n")
        time.sleep_ms(300)
        t_end = time.ticks_add(time.ticks_ms(), 2000)
        got_ok = False
        while time.ticks_diff(t_end, time.ticks_ms()) > 0:
            if uart.any():
                r = uart.read().decode("ascii", "ignore")
                if "OK" in r:
                    got_ok = True
                    break
                if "ERROR" in r:
                    break
            time.sleep_ms(100)
        if got_ok:
            ok("SIM800L AT OK (TX=%s RX=%s)" % (tx, rx))
        else:
            fail("SIM800L: no OK (check power 3.7-4.2V and TX/RX wiring)")
    except Exception as e:
        fail("SIM800L: %s" % e)


def main():
    print("=" * 50)
    print("Patrol device component test")
    print("=" * 50)

    test_lora()
    test_gps()
    test_button()
    test_led()
    test_buzzer()
    test_sim800l()

    print("\n" + "=" * 50)
    oks = sum(1 for r, _ in RESULTS if r == "OK")
    fails = sum(1 for r, _ in RESULTS if r == "FAIL")
    skips = sum(1 for r, _ in RESULTS if r == "SKIP")
    print("Summary: %d OK, %d FAIL, %d SKIP" % (oks, fails, skips))
    print("=" * 50)


if __name__ == "__main__":
    main()
