
import dht
import gc
import json
import network
import ntptime
import ssl
import time
from binascii import hexlify
from machine import Pin, unique_id
from umqtt.simple import MQTTClient, MQTTException
from secrets import WIFI_SSID, WIFI_PASSWORD
from lab8_keys import AES_KEY, HMAC_KEY
from protocol import Protocol, BROKER, PORT, CA_FILE, TELEMETRY, COMMAND

client_id = b"ia41-lab8-" + hexlify(unique_id())
wlan = network.WLAN(network.STA_IF)
sensor = dht.DHT22(Pin(15))
led = Pin(14, Pin.OUT, value=0)
protocol = Protocol(AES_KEY, HMAC_KEY)
epoch = 946684800 if time.gmtime(0)[0] == 2000 else 0
last_command = 0

def memory(stage):
    gc.collect()
    print(stage, "| free RAM:", gc.mem_free())

def wifi_connect():
    wlan.active(True)
    if not wlan.isconnected():
        wlan.connect(WIFI_SSID, WIFI_PASSWORD)
        start = time.ticks_ms()
        while not wlan.isconnected():
            if time.ticks_diff(time.ticks_ms(), start) >= 15000:
                status = wlan.status()
                wlan.disconnect()
                raise OSError("Wi-Fi status: %s" % status)
            time.sleep_ms(250)
    print("Wi-Fi OK:", wlan.ifconfig()[0])
    memory("Wi-Fi")

def on_command(topic, message):
    global last_command
    if topic != COMMAND:
        return
    try:
        body = protocol.unpack(message)
        cmd, stamp = body.split(b":")
        stamp = int(stamp)
        if cmd not in (b"ON", b"OFF"):
            raise ValueError("unknown command")
        if stamp <= last_command or abs(stamp // 1000 - (time.time() + epoch)) > 30:
            raise ValueError("old or repeated command")
    except ValueError as error:
        print("REJECT:", error, "| LED unchanged:", led.value())
        return
    last_command = stamp
    led.value(1 if cmd == b"ON" else 0)
    print("HMAC OK -> LED", cmd.decode())

class BrokerTLS:
    def __init__(self, ca):
        self.ca = ca

    def wrap_socket(self, sock, server_hostname):
        print("TCP OK, starting TLS")
        secured = ssl.wrap_socket(sock, server_hostname=server_hostname,
                                  cert_reqs=ssl.CERT_REQUIRED, cadata=self.ca)
        print("TLS OK, waiting for MQTT CONNACK")
        return secured

def serve(client):
    client.set_callback(on_command)
    print("Connecting to", BROKER, PORT)
    client.connect(timeout=30)
    print("MQTT OK, waiting for SUBACK")
    client.subscribe(COMMAND, qos=1)
    print("TLS + MQTT OK:", BROKER, PORT, "| SUB", COMMAND.decode())
    memory("TLS")
    next_pub = time.ticks_ms()
    while wlan.isconnected():
        client.check_msg()
        if time.ticks_diff(time.ticks_ms(), next_pub) >= 0:
            next_pub = time.ticks_add(time.ticks_ms(), 3000)
            try:
                sensor.measure()
            except OSError as error:
                print("DHT21 error:", error)
                client.ping()
                continue
            data = {"temp": sensor.temperature(), "humidity": sensor.humidity(),
                    "ts": time.time() + epoch, "led": led.value()}
            message = protocol.pack(json.dumps(data).encode())
            client.publish(TELEMETRY, message, qos=1)
            print("PUB", TELEMETRY.decode(), message.decode())
        time.sleep_ms(100)
    raise OSError("Wi-Fi disconnected")

def run():
    memory("Start")
    with open(CA_FILE, "rb") as f:
        tls = BrokerTLS(f.read())
    synced = False
    while True:
        client = None
        try:
            wifi_connect()
            if not synced:
                ntptime.settime()
                synced = True
                print("NTP OK:", time.gmtime())
            client = MQTTClient(client_id, BROKER, port=PORT, keepalive=60, ssl=tls)
            serve(client)
        except (OSError, MQTTException, MemoryError) as error:
            print("Connection error:", repr(error), "-> retry in 5 s")
        finally:
            if client is not None and client.sock is not None:
                client.sock.close()
        time.sleep(5)

run()
