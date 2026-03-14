# SIM800L GSM module - send SMS (MicroPython)
# Wiring: SIM800L TX -> ESP32 RX (SIM800L_RX_PIN), SIM800L RX -> ESP32 TX (SIM800L_TX_PIN)
# UART1, 9600 baud. Power SIM800L with 3.7V-4.2V (battery or external supply).

import time
import machine


def send_sms(phone_number, message, uart=None, tx_pin=None, rx_pin=None):
    """
    Send SMS via SIM800L. Uses UART1.
    phone_number: string e.g. "+639171234567" or "09171234567"
    message: string
    Returns True if OK, False on error or if uart/pins not given.
    """
    if uart is None:
        if tx_pin is None or rx_pin is None:
            return False
        uart = machine.UART(1, baudrate=9600, tx=tx_pin, rx=rx_pin)
    # Clean number (no spaces)
    phone = "".join(c for c in str(phone_number) if c in "0123456789+")
    if not phone:
        return False
    try:
        def at(cmd, wait_ok=500):
            uart.write(cmd + "\r\n")
            time.sleep_ms(100)
            t = time.ticks_ms()
            while time.ticks_diff(time.ticks_ms(), t) < wait_ok:
                if uart.any():
                    r = uart.read().decode("ascii", "ignore")
                    if "OK" in r:
                        return True
                    if "ERROR" in r:
                        return False
                time.sleep_ms(50)
            return False

        at("AT", 300)
        time.sleep_ms(200)
        at("AT+CMGF=1", 300)   # text mode
        time.sleep_ms(200)
        uart.write('AT+CMGS="{}"\r\n'.format(phone))
        time.sleep_ms(300)
        uart.write(message)
        time.sleep_ms(100)
        uart.write("\x1A")  # Ctrl+Z
        time.sleep_ms(300)
        t = time.ticks_ms()
        while time.ticks_diff(time.ticks_ms(), t) < 10000:
            if uart.any():
                r = uart.read().decode("ascii", "ignore")
                if "OK" in r or "+CMGS:" in r:
                    return True
                if "ERROR" in r:
                    return False
            time.sleep_ms(100)
        return False
    except Exception:
        return False
