import argparse
import json
from pc import ROOT, publish
from protocol import OTA
from ota import signature


def envelope(key, bad=False):
    code = (ROOT / "applogic_v2.py").read_text(encoding="utf-8")
    version = next(line.split('"')[1] for line in code.splitlines()
                   if line.startswith("VERSION = "))
    sig = signature(key, version, code)
    if bad:
        sig = ("1" if sig[0] == "0" else "0") + sig[1:]
    return {"version": version, "code": code, "sig": sig}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--bad", action="store_true", help="Test rejection of an invalid signature")
    args = parser.parse_args()
    from lab9_keys import OTA_KEY
    env = envelope(OTA_KEY, args.bad)
    print("OTA", env["version"], "| sig", env["sig"], "| invalid" if args.bad else "| signed")
    publish(OTA, json.dumps(env, ensure_ascii=False).encode())
