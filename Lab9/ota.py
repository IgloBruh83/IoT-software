import json
import os
import sys
from binascii import hexlify
from protocol import mac, matches

def signature(key, version, code):
    body = b"lab9/ota:" + version.encode() + b"\n" + code.encode()
    return hexlify(mac(key, body)).decode()

def version_tuple(version):
    parts = version.split(".")
    if len(parts) != 3 or not all(p.isdigit() for p in parts):
        raise ValueError("invalid version")
    return tuple(int(p) for p in parts)

def install(packet, key, current):
    if len(packet) > 8192:
        raise ValueError("OTA too large")
    env = json.loads(packet.decode())
    if not isinstance(env, dict):
        raise ValueError("invalid OTA")
    version, code, sig = (env.get(k) for k in ("version", "code", "sig"))
    if not all(isinstance(v, str) for v in (version, code, sig)):
        raise ValueError("invalid OTA fields")
    if not matches(signature(key, version, code).encode(), sig.encode()):
        raise ValueError("підпис невірний")
    if version_tuple(version) <= version_tuple(current.VERSION):
        raise ValueError("old or repeated version")

    path = "lab9_stage.py"
    try:
        with open(path, "wb") as f:
            f.write(code.encode())
        if "lab9_stage" in sys.modules:
            del sys.modules["lab9_stage"]
        import lab9_stage as candidate
        if candidate.VERSION != version or candidate.WIN != current.WIN or candidate.K <= 0:
            raise ValueError("incompatible detector")
        reason, score = candidate.decide(10, [10] * current.WIN, 50)
        if reason or score != 0:
            raise ValueError("detector self-test failed")
        replace = getattr(os, "replace", os.rename)
        replace(path, "applogic.py")
        sys.modules["applogic"] = candidate
        return candidate
    finally:
        if "lab9_stage" in sys.modules:
            del sys.modules["lab9_stage"]
        try:
            os.remove(path)
        except OSError:
            pass
