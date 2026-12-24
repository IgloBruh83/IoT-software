import dht
import json
import network
import time
from binascii import hexlify
from machine import Pin, unique_id
from umqtt.simple import MQTTClient

COLLECT = False
BROKER = "test.mosquitto.org"
CLIENT_ID = b"ia41-edge11-" + hexlify(unique_id())
T_ALERT = b"iis/ia-41/node-11/alerts"
T_BEAT = b"iis/ia-41/node-11/heartbeat"
PERIOD_MS = 2000

ALPHA = 0.02
MIN_STD = 0.5
K = 4.0
WARMUP = 50
ewma_mean = None
ewma_var = 0.0
n = 0

sensor = dht.DHT22(Pin(15))

def wifi_connect():
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)
    if not wlan.isconnected():
        wlan.connect("Wokwi-GUEST", "")
    for _ in range(40):
        if wlan.isconnected():
            print("Wi-Fi OK, IP:", wlan.ifconfig()[0])
            return
        time.sleep_ms(500)
    raise RuntimeError("Wi-Fi timeout")

def mqtt_connect():
    client = MQTTClient(CLIENT_ID, BROKER, port=1883, keepalive=120)
    client.connect()
    print("MQTT OK ->", BROKER)
    return client

def read_sensor():
    sensor.measure()
    return sensor.temperature()

def update_stats(x):
    global ewma_mean, ewma_var
    if ewma_mean is None:
        ewma_mean = x
        return
    diff = x - ewma_mean
    ewma_mean += ALPHA * diff
    ewma_var = (1 - ALPHA) * (ewma_var + ALPHA * diff * diff)

def zscore(x):
    if ewma_mean is None:
        return 0.0
    return (x - ewma_mean) / max(MIN_STD, ewma_var ** 0.5)

def is_anomaly(x):
    global n
    z = zscore(x)
    n += 1
    update_stats(x)
    return n > WARMUP and abs(z) > K, z

def collect_csv():
    print("timestamp,temperature")
    start = time.ticks_ms()
    for _ in range(120):
        now = time.ticks_ms()
        x = read_sensor()
        print("{},{}".format(time.ticks_diff(now, start), x))
        time.sleep_ms(max(0, PERIOD_MS - time.ticks_diff(time.ticks_ms(), now)))

def run():
    wifi_connect()
    client = mqtt_connect()
    start = time.ticks_ms()
    samples = alerts = 0
    while True:
        now = time.ticks_ms()
        x = read_sensor()
        alarm, z = is_anomaly(x)
        samples += 1
        print("n={} T={} C z={:.4f}".format(n, x, z))
        if n == WARMUP:
            print("Warmup complete")
        if alarm:
            msg = {"ts": time.time(), "value": x, "z": round(z, 4), "type": "anomaly"}
            client.publish(T_ALERT, json.dumps(msg).encode())
            alerts += 1
            print("ALERT ->", msg)

        time.sleep_ms(max(0, PERIOD_MS - time.ticks_diff(time.ticks_ms(), now)))
        if time.ticks_diff(time.ticks_ms(), start) >= 60000:
            beat = {"ts": time.time(), "mean": round(ewma_mean, 2)}
            client.publish(T_BEAT, json.dumps(beat).encode())
            print("Last minute: naive={}, edge={} ({} alerts + 1 heartbeat)".format(
                samples, alerts + 1, alerts))
            start = time.ticks_ms()
            samples = alerts = 0

if COLLECT:
    collect_csv()
else:
    run()
