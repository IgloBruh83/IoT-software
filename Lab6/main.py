import dht
import json
import network
import ntptime
import struct
import time
from binascii import hexlify
from machine import I2C, Pin, unique_id
from umqtt.simple import MQTTClient, MQTTException
from secrets import WIFI_SSID, WIFI_PASSWORD

BROKER = "test.mosquitto.org"
DEVICE = "node-11"
CLIENT_ID = b"ia41-node11-" + hexlify(unique_id())
TOPIC = b"iis/ia-41/node-11/telemetry"
PERIOD_MS = 3000
EPOCH_OFFSET = 946684800 if time.gmtime(0)[0] == 2000 else 0

ADS_ADDR = 0x48
ADS_CONFIG = b"\xc3\x83"  # AIN0, +/-4.096 V, 128 SPS, single shot
ADC_MAX = 26400  # 3.3 V / 125 uV

i2c = I2C(0, scl=Pin(14), sda=Pin(13), freq=100000)
sensor = dht.DHT22(Pin(15))
wlan = network.WLAN(network.STA_IF)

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
    print("Wi-Fi OK, IP:", wlan.ifconfig()[0])

def simulated_co2():
    i2c.writeto_mem(ADS_ADDR, 1, ADS_CONFIG)
    time.sleep_ms(15)
    raw = struct.unpack(">h", i2c.readfrom_mem(ADS_ADDR, 0, 2))[0]
    raw = max(0, min(raw, ADC_MAX))
    return 400 + round(raw * 1600 / ADC_MAX)

def read_sensors():
    sensor.measure()
    return {
        "device": DEVICE,
        "humidity": round(sensor.humidity(), 1),
        "co2": simulated_co2(),
        "ts": time.time() + EPOCH_OFFSET,
    }

def run():
    seq = 0
    delay = 3
    synced = False
    while True:
        client = None
        try:
            wifi_connect()
            if not synced:
                ntptime.settime()
                synced = True
                print("NTP OK, UTC:", time.gmtime())

            client = MQTTClient(CLIENT_ID, BROKER, port=1883, keepalive=30)
            try:
                client.connect(timeout=8)
            except TypeError:
                client.connect()
            client.sock.settimeout(8)
            print("MQTT OK:", BROKER)
            delay = 3

            while wlan.isconnected():
                start = time.ticks_ms()
                try:
                    data = read_sensors()
                except Exception as error:
                    print("Sensor error:", error)
                    client.sock.settimeout(8)
                    client.ping()
                    client.wait_msg()
                else:
                    data["seq"] = seq
                    payload = json.dumps(data)
                    client.sock.settimeout(8)
                    client.publish(TOPIC, payload.encode(), qos=1)
                    print("PUB", TOPIC.decode(), payload)
                    seq += 1
                elapsed = time.ticks_diff(time.ticks_ms(), start)
                time.sleep_ms(max(0, PERIOD_MS - elapsed))
            raise OSError("Wi-Fi disconnected")
        except (OSError, MQTTException) as error:
            print("Connection error:", error, "-> retry in", delay, "s")
        finally:
            if client is not None and client.sock is not None:
                client.sock.close()
        time.sleep(delay)
        delay = min(delay * 3, 25)
run()
