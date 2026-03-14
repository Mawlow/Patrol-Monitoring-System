# Patrol device: GPS + LoRa + emergency button (MicroPython)
# Matches circuit: Emergency Button + GPS NEO-6M + ESP32 DevKit -> LoRa SX1278 -> Gateway -> API -> Web Portal
# Plus visual (LED) and optional audio (buzzer) feedback.
import time
import machine
import config
import gps_parse
import lora_sx127x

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

lat, lon = 0.0, 0.0
button_pressed_at = 0
button_was_down = False
sent_this_press = False
line_buf = b""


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
    if lora.send(payload):
        print("LoRa sent:", payload)
    else:
        print("LoRa send failed")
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
    print("Hold button 2-3 sec to send emergency over LoRa.")
    print("LED blink (GPIO %d)... if no blink, try LED_ACTIVE_LOW in config" % config.LED_PIN)
    _led_blink(3)
    print("--- All system components running ---")
    while True:
        read_gps()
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
