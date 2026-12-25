import os
from pathlib import Path
import time
import paho.mqtt.client as mqtt

from protocol import BROKER, PORT, Protocol

ROOT = Path(__file__).resolve().parent


def setup():
    path = ROOT / "lab9_keys.py"
    if path.exists():
        print("Keeping existing lab9_keys.py")
        return
    with path.open("x", encoding="ascii") as f:
        f.write("from binascii import unhexlify\n")
        for name in ("AES_KEY", "HMAC_KEY", "OTA_KEY"):
            f.write(f"{name} = unhexlify(b'{os.urandom(32).hex()}')\n")
    print("Created lab9_keys.py")


def protocol():
    from lab9_keys import AES_KEY, HMAC_KEY
    return Protocol(AES_KEY, HMAC_KEY)


def publish(topic, packet):
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.connect_timeout = 10
    client.connect(BROKER, PORT, 30)
    try:
        def wait_for(done):
            deadline = time.monotonic() + 15
            while not done():
                if time.monotonic() >= deadline:
                    raise TimeoutError("MQTT timeout")
                rc = client.loop(timeout=0.5)
                if rc != mqtt.MQTT_ERR_SUCCESS:
                    raise ConnectionError(mqtt.error_string(rc))

        wait_for(client.is_connected)
        info = client.publish(topic.decode(), packet, qos=1, retain=False)
        if info.rc != mqtt.MQTT_ERR_SUCCESS:
            raise ConnectionError(mqtt.error_string(info.rc))
        wait_for(info.is_published)
        print("PUBACK", topic.decode(), "| Verify result on ESP32")
    finally:
        client.disconnect()


if __name__ == "__main__":
    setup()
