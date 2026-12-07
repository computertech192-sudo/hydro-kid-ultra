import time
from machine import Pin, disable_irq, enable_irq


class HX711:
    def __init__(self, dout, sck):
        self.dout = Pin(dout, Pin.IN)
        self.sck = Pin(sck, Pin.OUT, value=0)

    def read(self):
        while self.dout.value() == 1:
            time.sleep_ms(1)
        irq = disable_irq()
        val = 0
        for _ in range(24):
            self.sck.value(1)
            self.sck.value(0)
            val = (val << 1) | self.dout.value()
        self.sck.value(1)
        self.sck.value(0)
        enable_irq(irq)
        if val & 0x800000:
            val -= 0x1000000
        return val

    def read_avg(self, n=5):
        return sum(self.read() for _ in range(n)) / n
