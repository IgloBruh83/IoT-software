import random
import time
from machine import ADC, Pin

SAMPLES = 150
PERIOD_MS = 50

pot = ADC(Pin(13))
pot.atten(ADC.ATTN_11DB)
pot.width(ADC.WIDTH_12BIT)


def add_noise(original):
    roll = random.randint(1, 20)
    if roll == 20:
        return original
    if roll == 1:
        noise = random.choice([-1, 1]) * random.randint(1000, 2000)
    else:
        noise = random.randint(-100, 100)
    return max(0, min(4095, original + noise))


print("i,original,raw")
for i in range(SAMPLES):
    original = pot.read()
    raw = add_noise(original)
    print("{},{},{}".format(i, original, raw))
    time.sleep_ms(PERIOD_MS)
