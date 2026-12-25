
import argparse
import base64
import json
import os
from pathlib import Path
import ssl
import time
from urllib.request import urlopen

from protocol import Protocol, BROKER, PORT, CA_FILE, TELEMETRY, COMMAND

ROOT = Path(__file__).resolve().parent
CA = ROOT / CA_FILE

def prepare():
    keys = ROOT / "lab8_keys.py"
    if not keys.exists():
        with keys.open("x", encoding="ascii") as f:
            f.write("from binascii import unhexlify\n")
            for name in ("AES_KEY", "HMAC_KEY"):
                f.write(f"{name} = unhexlify(b'{os.urandom(32).hex()}')\n")
        print("Created lab8_keys.py")
    else:
        print("Keeping existing lab8_keys.py")
    if not CA.exists():
        with urlopen("https://test.mosquitto.org/ssl/mosquitto.org.der", timeout=15) as r:
            cert = r.read()
        ssl.create_default_context(cadata=cert)
        CA.write_bytes(cert)
    print("Ready:", CA.name)

def tamper(packet):
    payload, tag = packet.split(b".")
    raw = bytearray(base64.b64decode(payload))
    raw[-1] ^= 1
    return base64.b64encode(raw) + b"." + tag

def selftest():
    aes = os.urandom(32)
    protocol = Protocol(aes, os.urandom(32))
    other = Protocol(aes, os.urandom(32))
    data = b'{"temp":24.5,"humidity":58.0}'
    packet = protocol.pack(data)
    if protocol.unpack(packet) != data:
        raise RuntimeError("Round-trip failed")
    print("HMAC OK:", data.decode())
    for name, receiver, message in (("Modified ciphertext", protocol, tamper(packet)),
                                    ("Wrong HMAC key", other, packet)):
        try:
            receiver.unpack(message)
        except ValueError as error:
            if str(error) != "invalid HMAC":
                raise
            print(name, "-> REJECT:", error)
        else:
            raise RuntimeError("Unexpected acceptance")

def run(mode, cmd):
    import paho.mqtt.client as mqtt
    from lab8_keys import AES_KEY, HMAC_KEY

    protocol = Protocol(AES_KEY, HMAC_KEY)
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.connect_timeout = 30
    tls = ssl.create_default_context(cadata=CA.read_bytes())
    # Тестовий CA Mosquitto не має Key Usage. Перевірки CA та імені залишаємо.
    if BROKER == "test.mosquitto.org" and CA.name == "mosquitto.org.der":
        tls.verify_flags &= ~ssl.VERIFY_X509_STRICT
    client.tls_set_context(tls)

    def connected(client, userdata, flags, reason_code, properties):
        if reason_code.is_failure:
            raise ConnectionError(str(reason_code))
        print("TLS + MQTT OK:", BROKER, PORT)
        if mode == "listen":
            client.subscribe(TELEMETRY.decode(), qos=1)
            print("SUB", TELEMETRY.decode())

    def received(client, userdata, msg):
        print("RX", msg.payload[:1024])
        try:
            data = json.loads(protocol.unpack(msg.payload))
        except ValueError as error:
            print("REJECT:", error)
            return
        print("HMAC OK:", data)

    client.on_connect = connected
    client.on_message = received

    def wait_for(ready, ack):
        deadline = time.monotonic() + 30
        while not ready():
            left = deadline - time.monotonic()
            if left <= 0:
                raise TimeoutError(f"No MQTT {ack} within 30 s")
            rc = client.loop(timeout=min(1.0, left))
            if rc != mqtt.MQTT_ERR_SUCCESS:
                raise ConnectionError(f"Waiting for {ack}: {mqtt.error_string(rc)}")

    def connect():
        for attempt in range(1, 4):
            try:
                started = time.monotonic()
                client.connect(BROKER, PORT, keepalive=30)
                print(f"TCP + TLS OK in {time.monotonic() - started:.1f} s, waiting for MQTT")
                wait_for(client.is_connected, "CONNACK")
                return
            except ssl.SSLCertVerificationError:
                raise
            except OSError as error:
                client.disconnect()
                print(f"Connection attempt {attempt}/3 failed: {error}")
                if attempt == 3:
                    raise
                time.sleep(2 * attempt)

    def send(action, command):
        signer = Protocol(AES_KEY, os.urandom(32)) if action == "wrong" else protocol
        body = f"{command}:{time.time_ns() // 1_000_000}".encode()
        packet = signer.pack(body)
        if action == "tamper":
            packet = tamper(packet)
        result = client.publish(COMMAND.decode(), packet, qos=1, retain=False)
        if result.rc != mqtt.MQTT_ERR_SUCCESS:
            raise ConnectionError(mqtt.error_string(result.rc))
        wait_for(result.is_published, "PUBACK")
        print("Broker received:", action, command, "| Check ESP32 for LED state")

    try:
        connect()
        if mode == "listen":
            client.loop_forever()
        elif mode == "demo":
            steps = [("send", "ON"), ("tamper", "OFF"), ("wrong", "OFF"), ("send", "OFF")]
            for index, (action, command) in enumerate(steps):
                if index:
                    time.sleep(6)
                    if client.loop(timeout=0.1) != mqtt.MQTT_ERR_SUCCESS:
                        connect()
                send(action, command)
        else:
            send(mode, cmd)
    finally:
        client.disconnect()

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["setup", "test", "listen", "send", "tamper", "wrong", "demo"])
    parser.add_argument("cmd", nargs="?", choices=["ON", "OFF"], type=str.upper)
    args = parser.parse_args()
    if args.mode == "setup":
        prepare()
    elif args.mode == "test":
        selftest()
    elif args.mode in ("send", "tamper", "wrong") and not args.cmd:
        parser.error("Specify ON or OFF")
    else:
        try:
            run(args.mode, args.cmd)
        except KeyboardInterrupt:
            pass
        except OSError as error:
            parser.exit(1, f"MQTT/TLS: {error}\n")
