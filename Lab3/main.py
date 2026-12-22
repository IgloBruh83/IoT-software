import time
from machine import ADC, Pin

LOW = 1550
HIGH = 2150
THRESHOLD = (LOW + HIGH) // 2
PERIOD_MS = 300

pot = ADC(Pin(13))
pot.atten(ADC.ATTN_11DB)
pot.width(ADC.WIDTH_12BIT)

red_led = Pin(14, Pin.OUT, value=0)
green_led = Pin(2, Pin.OUT, value=0)

def read_level():
    return pot.read()

class HysteresisFSM:
    def __init__(self, low, high):
        if low >= high:
            raise ValueError("low must be less than high")
        self.low = low
        self.high = high
        self.state = False

    def update(self, value):
        if value <= self.low:
            self.state = True
        elif value >= self.high:
            self.state = False
        return self.state

fsm = HysteresisFSM(LOW, HIGH)
green_state = False
red_switches = 0
green_switches = 0

while True:
    value = read_level()
    previous_red = fsm.state
    red_state = fsm.update(value)
    if red_state != previous_red:
        red_led.value(red_state)
        red_switches += 1

    previous_green = green_state
    green_state = value <= THRESHOLD
    if green_state != previous_green:
        green_led.value(green_state)
        green_switches += 1

    print("value={:4d} | RED state={} switches={} | GREEN state={} switches={}".format(
        value, "ON" if red_state else "OFF", red_switches,
        "ON" if green_state else "OFF", green_switches
    ))
    time.sleep_ms(PERIOD_MS)
