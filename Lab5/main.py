import network
import random
import time
from binascii import hexlify
from machine import Pin, unique_id
from umqtt.simple import MQTTClient, MQTTException
from secrets import WIFI_SSID, WIFI_PASSWORD

BROKER = "test.mosquitto.org"
CLIENT_ID = b"kpi-node-" + hexlify(unique_id())
BASE = b"iot/kpi/ia41-node11"
T_TELE = BASE + b"/telemetry"
T_STATUS = BASE + b"/status"
T_CMD = BASE + b"/cmd"

BASE_DELAY = 3
FACTOR = 3
CAP = 25
PERIOD_MS = 5000
TIMEOUT = 8

led = Pin(14, Pin.OUT, value=0)
wlan = network.WLAN(network.STA_IF)
status_reply = None

def wifi_connect():
    if not wlan.isconnected():
        wlan.active(True)
        wlan.config(reconnects=0)
        wlan.connect(WIFI_SSID, WIFI_PASSWORD)
        start = time.ticks_ms()
        while not wlan.isconnected():
            status = wlan.status()
            failed = status in (network.STAT_NO_AP_FOUND, network.STAT_WRONG_PASSWORD,
                                network.STAT_CONNECT_FAIL)
            if failed or time.ticks_diff(time.ticks_ms(), start) >= 15000:
                wlan.disconnect()
                raise OSError("Wi-Fi status: {}".format(status))
            time.sleep_ms(250)
    print("Wi-Fi OK:", wlan.ifconfig()[0])

def on_command(topic, msg):
    global status_reply
    cmd = msg.strip().upper()
    print("CMD:", cmd)
    if cmd == b"ON":
        led.value(1)
    elif cmd == b"OFF":
        led.value(0)
    elif cmd == b"STATUS":
        status_reply = b"LED ON" if led.value() else b"LED OFF"

def mqtt_connect(client):
    client.set_last_will(T_STATUS, b"offline", retain=True, qos=1)
    client.set_callback(on_command)
    try:
        client.connect(timeout=TIMEOUT)
    except TypeError:
        client.connect()
    client.sock.settimeout(TIMEOUT)
    client.subscribe(T_CMD, qos=1)
    client.sock.settimeout(TIMEOUT)
    client.publish(T_STATUS, b"online", retain=True, qos=1)
    print("MQTT OK, subscribed to", T_CMD.decode())

def read_sensor():
    return 20 + random.getrandbits(4) / 10

def run():
    global status_reply
    delay = BASE_DELAY
    while True:
        client = None
        try:
            wifi_connect()
            client = MQTTClient(CLIENT_ID, BROKER, port=1883, keepalive=15)
            mqtt_connect(client)
            delay = BASE_DELAY
            next_pub = time.ticks_ms()
            while wlan.isconnected():
                client.check_msg()
                if status_reply is not None:
                    reply = status_reply
                    status_reply = None
                    client.sock.settimeout(TIMEOUT)
                    client.publish(T_STATUS, reply, retain=False, qos=1)
                    print("STATUS:", reply.decode())

                now = time.ticks_ms()
                if time.ticks_diff(now, next_pub) >= 0:
                    payload = '{{"t": {:.1f}}}'.format(read_sensor())
                    client.sock.settimeout(TIMEOUT)
                    client.publish(T_TELE, payload.encode(), qos=1)
                    print("PUB:", payload)
                    next_pub = time.ticks_add(now, PERIOD_MS)
                time.sleep_ms(100)
            raise OSError("Wi-Fi disconnected")
        except (OSError, MQTTException) as error:
            print("Link lost:", error, "-> retry in", delay, "s")
        finally:
            if client is not None and client.sock is not None:
                client.sock.close()

        time.sleep(delay)
        delay = min(delay * FACTOR, CAP)

run()
