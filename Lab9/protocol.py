import os
import sys
from binascii import a2b_base64, b2a_base64, hexlify

BROKER = "broker.hivemq.com"
PORT = 1883
BASE = b"iis/ia-41/node-11/lab9"
TELEMETRY = BASE + b"/telemetry"
ALERTS = BASE + b"/alerts"
STATUS = BASE + b"/status"
COMMAND = BASE + b"/cmd"
OTA = BASE + b"/ota"

if sys.implementation.name == "micropython":
    import cryptolib
    from hashlib import sha256

    def aes_cbc(key, iv, data, encrypt):
        cipher = cryptolib.aes(key, 2, iv)
        return cipher.encrypt(data) if encrypt else cipher.decrypt(data)

    def mac(key, data):
        block = key + bytes(32)
        inner = bytes(b ^ 0x36 for b in block)
        outer = bytes(b ^ 0x5c for b in block)
        return sha256(outer + sha256(inner + data).digest()).digest()

    def matches(a, b):
        if len(a) != len(b):
            return False
        diff = 0
        for i in range(len(a)):
            diff |= a[i] ^ b[i]
        return diff == 0
else:
    import hmac
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

    def aes_cbc(key, iv, data, encrypt):
        cipher = Cipher(algorithms.AES(key), modes.CBC(iv))
        ctx = cipher.encryptor() if encrypt else cipher.decryptor()
        return ctx.update(data) + ctx.finalize()

    def mac(key, data):
        return hmac.digest(key, data, "sha256")

    matches = hmac.compare_digest


class Protocol:
    def __init__(self, aes_key, hmac_key):
        if len(aes_key) != 32 or len(hmac_key) != 32 or aes_key == hmac_key:
            raise ValueError("Expected two different 32-byte keys")
        self.aes_key = aes_key
        self.hmac_key = hmac_key

    def pack(self, topic, data):
        iv = os.urandom(16)
        n = 16 - len(data) % 16
        padded = data + bytes([n]) * n
        ciphertext = aes_cbc(self.aes_key, iv, padded, True)
        payload = b2a_base64(iv + ciphertext).strip()
        return payload + b"." + hexlify(mac(self.hmac_key, topic + b":" + payload))

    def unpack(self, topic, message):
        if len(message) > 1024 or message.count(b".") != 1:
            raise ValueError("invalid packet")
        payload, tag = message.split(b".")
        if not matches(hexlify(mac(self.hmac_key, topic + b":" + payload)), tag):
            raise ValueError("invalid HMAC")
        raw = a2b_base64(payload)
        if len(raw) < 32 or len(raw) % 16:
            raise ValueError("invalid length")
        data = aes_cbc(self.aes_key, raw[:16], raw[16:], False)
        n = data[-1]
        if not 1 <= n <= 16 or data[-n:] != bytes([n]) * n:
            raise ValueError("invalid padding")
        return data[:-n]

