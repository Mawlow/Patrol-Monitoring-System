# Minimal SX1276/77/78 LoRa driver for MicroPython (ESP32)
# SPI only; DIO0 optional for IRQ. Uses polling for receive.

import machine
import time

# SX127x registers
REG_FIFO = 0x00
REG_OPMODE = 0x01
REG_FRF_MSB = 0x06
REG_FRF_MID = 0x07
REG_FRF_LSB = 0x08
REG_PA_CONFIG = 0x09
REG_FIFO_TX_BASE = 0x0E
REG_FIFO_ADDR_PTR = 0x0D
REG_FIFO_RX_CURR = 0x10
REG_IRQ_FLAGS = 0x12
REG_RX_NB_BYTES = 0x13
REG_PAYLOAD_LENGTH = 0x22
REG_MODEM_CONFIG1 = 0x1D
REG_MODEM_CONFIG2 = 0x1E
REG_MODEM_CONFIG3 = 0x26
REG_SYNC_WORD = 0x39
REG_VERSION = 0x42

MODE_LORA = 0x80
MODE_TX = 0x83
MODE_RX_CONT = 0x85
MODE_STDBY = 0x81
IRQ_TX_DONE = 0x08
IRQ_RX_DONE = 0x40
IRQ_PAYLOAD_CRC_ERROR = 0x20

# Frf = (freq_hz * 2^19) / 32e6  for 32 MHz crystal
def freq_to_reg(freq_mhz):
    f = int(freq_mhz * 1e6)
    return (f * (1 << 19)) // 32_000_000


class SX127x:
    def __init__(self, spi_id=1, nss_pin=5, rst_pin=14, dio0_pin=2, freq_mhz=433):
        self.nss = machine.Pin(nss_pin, machine.Pin.OUT, value=1)
        self.rst = machine.Pin(rst_pin, machine.Pin.OUT, value=1)
        self.dio0 = machine.Pin(dio0_pin, machine.Pin.IN)
        self.spi = machine.SPI(spi_id, baudrate=1_000_000, polarity=0, phase=0,
                              sck=machine.Pin(18), miso=machine.Pin(19), mosi=machine.Pin(23))
        self._freq_mhz = freq_mhz

    def _read(self, addr):
        self.nss.off()
        self.spi.write(bytes([addr & 0x7F]))
        buf = self.spi.read(1)
        self.nss.on()
        return buf[0] if buf else 0

    def _write(self, addr, val):
        self.nss.off()
        self.spi.write(bytes([0x80 | (addr & 0x7F), val]))
        self.nss.on()

    def reset(self):
        self.rst.off()
        time.sleep_ms(10)
        self.rst.on()
        time.sleep_ms(10)

    def begin(self):
        self.reset()
        self._write(REG_OPMODE, MODE_LORA | 0x00)  # LoRa + sleep
        time.sleep_ms(10)
        self._write(REG_OPMODE, MODE_STDBY)
        time.sleep_ms(10)
        r = freq_to_reg(self._freq_mhz)
        self._write(REG_FRF_MSB, (r >> 16) & 0xFF)
        self._write(REG_FRF_MID, (r >> 8) & 0xFF)
        self._write(REG_FRF_LSB, r & 0xFF)
        return True

    def read_chip_version(self):
        """Expect 0x12 for SX127x. 0x00 = check SPI/wiring/power."""
        return self._read(REG_VERSION)

    def set_modem_config(self, sf=10, bw_khz=125, coding_rate=8):
        """Set spreading factor, bandwidth, coding rate for longer range. Must match on sender and receiver.
        sf: 7-12 (higher = longer range, slower). bw_khz: 125 typical. coding_rate: 5,6,7,8 for 4/5,4/6,4/7,4/8."""
        self._write(REG_OPMODE, MODE_STDBY)
        time.sleep_ms(2)
        # ModemConfig1: BW (7:4), CR (3:1). BW 125kHz=7. CR 4/5=1, 4/6=2, 4/7=3, 4/8=4
        bw_val = 7 if bw_khz == 125 else (9 if bw_khz == 250 else 7)
        cr_val = min(max(coding_rate, 5), 8) - 4  # 5->1, 6->2, 7->3, 8->4
        self._write(REG_MODEM_CONFIG1, (bw_val << 4) | (cr_val << 1))
        # ModemConfig2: SF (7:4), TxContinuousMode=0, RxPayloadCrcOn=1
        sf_val = min(max(sf, 6), 12)
        self._write(REG_MODEM_CONFIG2, (sf_val << 4) | 0x04)
        # ModemConfig3: LowDataRateOptimize for SF11/SF12 (improves sensitivity)
        self._write(REG_MODEM_CONFIG3, 0x0C if sf_val >= 11 else 0x04)
        return True

    def set_tx_power(self, power_dbm=17):
        """Set TX power in dBm (2-17 for PA_BOOST). Higher = longer range. Use 14 if 17 is not allowed in your region."""
        power_dbm = min(max(power_dbm, 2), 17)
        # PA_BOOST: PaSelect=1, MaxPower=7, OutputPower 0-15 -> 2+OutputPower dBm
        self._write(REG_PA_CONFIG, 0x80 | (7 << 4) | (power_dbm - 2))
        return True

    def set_sync_word(self, sw):
        self._write(REG_SYNC_WORD, sw & 0xFF)

    def send(self, data):
        if isinstance(data, str):
            data = data.encode("utf-8")
        self._write(REG_OPMODE, MODE_STDBY)
        time.sleep_ms(2)
        self._write(REG_FIFO_ADDR_PTR, 0)
        self._write(REG_FIFO_TX_BASE, 0)
        for b in data:
            self._write(REG_FIFO, b)
        self._write(REG_PAYLOAD_LENGTH, len(data))
        self._write(REG_OPMODE, MODE_TX)
        t = time.ticks_ms()
        while time.ticks_diff(time.ticks_ms(), t) < 5000:
            if self._read(REG_IRQ_FLAGS) & IRQ_TX_DONE:
                self._write(REG_IRQ_FLAGS, 0xFF)
                self._write(REG_OPMODE, MODE_STDBY)
                return True
            time.sleep_ms(5)
        self._write(REG_OPMODE, MODE_STDBY)
        return False

    def begin_receive(self):
        """Call once to start listening (gateway)."""
        self._write(REG_OPMODE, MODE_RX_CONT)
        time.sleep_ms(2)

    def recv_packet(self):
        """Poll for received packet. Returns bytes or None. Call begin_receive() first for gateway."""
        irq = self._read(REG_IRQ_FLAGS)
        if irq & IRQ_PAYLOAD_CRC_ERROR:
            self._write(REG_IRQ_FLAGS, 0xFF)
            return None
        if irq & IRQ_RX_DONE:
            n = self._read(REG_RX_NB_BYTES)
            addr = self._read(REG_FIFO_RX_CURR)
            self._write(REG_FIFO_ADDR_PTR, addr)
            data = bytearray(n)
            for i in range(n):
                data[i] = self._read(REG_FIFO)
            self._write(REG_IRQ_FLAGS, 0xFF)
            return bytes(data)
        return None
