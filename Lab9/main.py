import dht
import gc
import json
import network
import ntptime
import struct
import sys
import time
from binascii import hexlify
from machine import Pin, I2C, unique_id
from umqtt.simple import MQTTClient

import applogic
from ota import install
from protocol import Protocol, BROKER, PORT, TELEMETRY, ALERTS, COMMAND, STATUS, OTA
from lab9_keys import AES_KEY, HMAC_KEY, OTA_KEY
from secrets import WIFI_SSID, WIFI_PASSWORD

SAMPLE_MS = 3000
ECO_MS = 10000
EPOCH = 946684800 if time.gmtime(0)[0] == 2000 else 0
CLIENT_ID = b"ia41-lab9-" + hexlify(unique_id())
i2c = I2C(0, scl=Pin(14), sda=Pin(13), freq=100000)
sensor = dht.DHT22(Pin(15))
wlan = network.WLAN(network.STA_IF)
crypto = Protocol(AES_KEY, HMAC_KEY)
pm_window, noise_window = [], []
eco = False
last_command = 0
changed = True


def adc(config):
    i2c.writeto_mem(0x48, 1, config)
    time.sleep_ms(15)
    raw = struct.unpack(">h", i2c.readfrom_mem(0x48, 0, 2))[0]
    return max(0, min(raw, 26400)) / 26400


def sample(seq):
    pm = round(150 * adc(b"\xc3\x83"), 1)
    noise = round(30 + 90 * adc(b"\xd3\x83"), 1)
    pm_alarm, pm_score = applogic.decide(pm, pm_window, 50)
    noise_alarm, noise_score = applogic.decide(noise, noise_window, 70)
    temp = humidity = None
    try:
        sensor.measure()
        temp = round(sensor.temperature(), 1)
        humidity = round(sensor.humidity(), 1)
    except Exception as error:
        print("DHT21 error:", error)
    return {"ts": time.time() + EPOCH, "seq": seq, "pm25": pm, "noise": noise,
            "temp": temp, "humidity": humidity, "pm_alarm": pm_alarm,
            "noise_alarm": noise_alarm, "pm_score": pm_score, "noise_score": noise_score,
            "version": applogic.VERSION, "k": applogic.K, "eco": eco}


def on_message(topic, packet):
    global applogic, eco, last_command, changed
    try:
        if topic == OTA:
            gc.collect()
            applogic = install(packet, OTA_KEY, applogic)
            print("OTA застосовано: applogic", applogic.VERSION, "K =", applogic.K)
        elif topic == COMMAND:
            mode, stamp = crypto.unpack(COMMAND, packet).split(b":")
            stamp = int(stamp)
            if mode not in (b"ECO_ON", b"ECO_OFF"):
                raise ValueError("unknown command")
            if stamp <= last_command or abs(stamp // 1000 - time.time() - EPOCH) > 30:
                raise ValueError("old or repeated command")
            last_command = stamp
            eco = mode == b"ECO_ON"
            print("HMAC OK ->", mode.decode())
        else:
            return
        changed = True
    except Exception as error:
        print("OTA ВІДКИНУТО:" if topic == OTA else "CMD REJECT:", error,
              "| version", applogic.VERSION)


def connect():
    gc.collect()
    print("MQTT CONNECT", BROKER, PORT)
    client = MQTTClient(CLIENT_ID, BROKER, port=PORT, keepalive=30)
    client.set_last_will(STATUS, b"offline", retain=True, qos=1)
    client.set_callback(on_message)
    try:
        client.connect(timeout=10)
        print("CONNACK OK | SUB", COMMAND.decode())
        client.subscribe(COMMAND, qos=1)
        print("SUBACK cmd OK | SUB", OTA.decode())
        client.subscribe(OTA, qos=1)
        print("SUBACK ota OK | PUB online")
        client.publish(STATUS, b"online", retain=True, qos=1)
    except Exception:
        if client.sock:
            client.sock.close()
        raise
    print("MQTT OK", BROKER, PORT, "| applogic", applogic.VERSION, "K =", applogic.K)
    return client


def send(client, topic, data):
    packet = crypto.pack(topic, json.dumps(data).encode())
    client.sock.settimeout(6)
    client.publish(topic, packet, qos=1)
    print("PUB", topic.decode(), data["seq"], "| sent", time.time() + EPOCH)


def run():
    global changed
    wlan.active(True)
    wlan.config(reconnects=0)
    client = data = wifi_start = previous = None
    synced = False
    seq, delay = 0, 3
    next_sample = retry = next_pub = time.ticks_ms()
    while True:
        now = time.ticks_ms()
        fresh = time.ticks_diff(now, next_sample) >= 0
        if fresh:
            next_sample = time.ticks_add(now, SAMPLE_MS)
            try:
                seq += 1
                data = sample(seq)
                print("READ", seq, "PM", data["pm25"], "noise", data["noise"],
                      "T", data["temp"], "RH", data["humidity"],
                      "score", data["pm_score"], data["noise_score"],
                      "K", data["k"], data["version"])
                if data["pm_alarm"] or data["noise_alarm"]:
                    print("ALERT | PM:", data["pm_alarm"], "| noise:", data["noise_alarm"])
            except OSError as error:
                data = None
                print("ADS1115 error:", error)
        try:
            # Поки очікуємо Wi-Fi або чергову спробу, цикл продовжує опитування.
            if client is None and time.ticks_diff(now, retry) >= 0:
                if wlan.isconnected():
                    wifi_start = None
                    if not synced:
                        ntptime.settime()
                        synced = True
                        print("NTP OK", time.gmtime())
                    client = connect()
                    delay, previous, changed = 3, None, True
                    data = None  # перший пакет тільки після синхронізації
                elif wifi_start is None:
                    wlan.connect(WIFI_SSID, WIFI_PASSWORD)
                    wifi_start = now
                elif wlan.status() < 0 or time.ticks_diff(now, wifi_start) > 15000:
                    wlan.disconnect()
                    raise OSError("Wi-Fi timeout")

            if client is not None:
                if not wlan.isconnected():
                    raise OSError("Wi-Fi lost")
                if data is not None:
                    state = (data["pm_alarm"], data["noise_alarm"])
                    if fresh and state != previous:
                        if any(state):
                            send(client, ALERTS, data)
                        if previous is not None:
                            changed = True
                        previous = state
                    # ECO передає останній відлік кожні 10 с. Новий стан не чекає таймера.
                    eco_due = eco and not changed and time.ticks_diff(now, next_pub) >= 0
                    if (fresh and (changed or not eco)) or eco_due:
                        changed = False
                        send(client, TELEMETRY, data)
                        next_pub = time.ticks_add(now, ECO_MS)
                elif fresh:
                    client.sock.settimeout(6)
                    client.ping()
                client.check_msg()
        except Exception as error:
            if not isinstance(error, OSError):
                sys.print_exception(error)
            if client is not None:
                client.sock.close()
            client = wifi_start = None
            print("Connection error:", repr(error), "| retry in", delay, "s")
            retry = time.ticks_add(time.ticks_ms(), delay * 1000)
            delay = min(25, delay * 3)
        time.sleep_ms(80)


if __name__ == "__main__":
    run()
