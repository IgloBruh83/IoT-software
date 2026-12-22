import json
import time
from machine import ADC, Pin

DEVICE_ID = "esp32-node-11"
METRIC = "level"
PERIOD_S = 3

pot = ADC(Pin(13))
pot.atten(ADC.ATTN_11DB)
pot.width(ADC.WIDTH_12BIT)

def read_value():
    raw = pot.read()
    return round(raw / 4095 * 100, 1)

def build_telemetry(device_id, metric, value):
    return {
        "device_id": device_id,
        "metric": metric,
        "value": value,
        "ts": time.time(),
    }

while True:
    msg = build_telemetry(DEVICE_ID, METRIC, read_value())
    print(json.dumps(msg))
    time.sleep(PERIOD_S)
