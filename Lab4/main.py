import gc
import json
import network
import random
import time
from umqtt.simple import MQTTClient
from secrets import WIFI_SSID, WIFI_PASSWORD

GROUP = "ia-41"
DEVICE = "node-11"
BROKER = "test.mosquitto.org"
CLIENT_ID = "{}-{}-{:06x}".format(GROUP, DEVICE, random.getrandbits(24)).encode()
PREFIX = "iis/{}/{}".format(GROUP, DEVICE)
TOPIC_TELE = (PREFIX + "/telemetry").encode()
TOPIC_CMD = (PREFIX + "/cmd").encode()
PERIOD_MS = 4000

def show_memory(stage):
    gc.collect()
    print(stage, "| Free heap:", gc.mem_free(), "bytes")

def wifi_connect():
    if not WIFI_SSID:
        raise ValueError("Set WIFI_SSID in secrets.py")
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)
    if not wlan.isconnected():
        wlan.connect(WIFI_SSID, WIFI_PASSWORD)
        start = time.ticks_ms()
        while not wlan.isconnected():
            if time.ticks_diff(time.ticks_ms(), start) >= 20000:
                raise OSError("Wi-Fi timeout, status: {}".format(wlan.status()))
            time.sleep_ms(250)
    print("Wi-Fi OK, IP:", wlan.ifconfig()[0])
    return wlan

def sync_time():
    try:
        import ntptime
        ntptime.settime()
    except (ImportError, OSError) as error:
        print("NTP unavailable, ts = null:", error)
        return None
    print("NTP OK, UTC:", time.gmtime())
    return 946684800 if time.gmtime(0)[0] == 2000 else 0

def on_message(topic, msg):
    print("CMD <-", topic.decode(), ":", msg)

def mqtt_connect():
    client = MQTTClient(CLIENT_ID, BROKER, port=1883, keepalive=60)
    client.set_callback(on_message)
    client.connect()
    client.subscribe(TOPIC_CMD)
    print("MQTT OK:", BROKER, "| SUB", TOPIC_CMD.decode())
    return client

def publish_telemetry(client, wlan, seq, epoch_offset):
    now = time.ticks_ms()
    payload = json.dumps({
        "device": DEVICE,
        "temp": round(20 + (now % 5000) / 500, 1),
        "hum": round(45 + (now % 3000) / 300, 1),
        "vbat": round(3.3 + random.randint(-5, 5) / 100, 2),
        "rssi": wlan.status("rssi"),
        "seq": seq,
        "ts": time.time() + epoch_offset if epoch_offset is not None else None,
    })
    client.publish(TOPIC_TELE, payload.encode())
    print("PUB", TOPIC_TELE.decode(), payload)

def main():
    show_memory("After imports")
    wlan = wifi_connect()
    show_memory("After Wi-Fi")
    epoch_offset = sync_time()
    client = mqtt_connect()
    show_memory("After NTP and MQTT")
    seq = 0
    next_pub = time.ticks_ms()
    try:
        while True:
            client.check_msg()
            now = time.ticks_ms()
            if time.ticks_diff(now, next_pub) >= 0:
                publish_telemetry(client, wlan, seq, epoch_offset)
                seq += 1
                next_pub = time.ticks_add(now, PERIOD_MS)
                if seq == 100:
                    show_memory("After 100 publications")
            time.sleep_ms(50)
    finally:
        client.disconnect()

main()
