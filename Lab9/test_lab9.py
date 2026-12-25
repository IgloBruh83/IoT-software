"""Локальні тести на штучних даних, без підключення до брокера або плати."""
import contextlib
import json
import os
import sqlite3
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import applogic
import bridge
import ota
import publish_update
from pc import ROOT
from protocol import Protocol, ALERTS, TELEMETRY, COMMAND, STATUS


class Lab9(unittest.TestCase):
    def setUp(self):
        self.crypto = Protocol(os.urandom(32), os.urandom(32))

    def test_limits_and_zero_variance(self):
        history = []
        for _ in range(10):
            self.assertEqual(applogic.decide(50, history, 50), ("", None))
        self.assertEqual(applogic.decide(50, history, 50), ("", 0))
        self.assertEqual(applogic.decide(51, history, 50), ("limit", 1))
        self.assertEqual(applogic.decide(71, [], 70), ("limit", None))
        self.assertEqual(applogic.decide(23, [20]*10, 50), ("", 3))

    def test_packet(self):
        packet = self.crypto.pack(COMMAND, b"ECO_ON:123")
        self.assertEqual(self.crypto.unpack(COMMAND, packet), b"ECO_ON:123")
        with self.assertRaises(ValueError):
            self.crypto.unpack(ALERTS, packet)
        with self.assertRaises(ValueError):
            self.crypto.unpack(COMMAND, b"!" + packet[1:])

    def test_database_and_dashboard(self):
        db = bridge.database(":memory:")
        self.addCleanup(db.close)
        now = int(time.time())
        row = dict(ts=now, seq=42, pm25=58, noise=42, temp=None, humidity=None,
                   pm_alarm="limit", noise_alarm="", pm_score=3.6, noise_score=1.0,
                   version="1.1.0", k=3.0, eco=True)
        bridge.receive(db, self.crypto, STATUS, b"online")
        for topic in [TELEMETRY, ALERTS, TELEMETRY]:
            packet = self.crypto.pack(topic, json.dumps(row).encode())
            bridge.receive(db, self.crypto, topic, packet)
        with self.assertRaises(ValueError):
            bridge.receive(db, self.crypto, TELEMETRY, b"!" + packet[1:])
        old = self.crypto.pack(TELEMETRY, json.dumps(dict(row, ts=now-100)).encode())
        with self.assertRaises(ValueError):
            bridge.receive(db, self.crypto, TELEMETRY, old)
        flow = json.loads((ROOT / "flows.json").read_text(encoding="utf-8"))
        sql = next(n["sql"] for n in flow if n["type"] == "sqlite")
        db.row_factory = sqlite3.Row
        rows = db.execute(sql).fetchall()
        self.assertEqual(len(rows), 1)
        self.assertEqual(dict(rows[0]), dict(row, alert=1, state="online"))
        bridge.receive(db, self.crypto, STATUS, b"offline")
        self.assertEqual(db.execute(sql).fetchone()["state"], "offline")

    def test_update(self):
        key = os.urandom(32)
        good = publish_update.envelope(key)
        bad = publish_update.envelope(key, bad=True)
        packet = json.dumps(good).encode()
        with tempfile.TemporaryDirectory() as work, contextlib.chdir(work), \
                patch.object(sys, "path", [work] + sys.path), patch.dict(sys.modules):
            path = Path("applogic.py")
            path.write_bytes((ROOT / path).read_bytes())
            before = path.read_bytes()
            for env in [bad, dict(good, version="9.0.0"), dict(good, code="")]:
                with self.assertRaises(ValueError):
                    ota.install(json.dumps(env).encode(), key, applogic)
                self.assertEqual(path.read_bytes(), before)
            newer = ota.install(packet, key, applogic)
            self.assertEqual(newer.VERSION, "1.2.0")
            self.assertEqual(path.read_bytes(), good["code"].encode())
            with self.assertRaises(ValueError):
                ota.install(packet, key, newer)
            for module, reason in [(applogic, "spike"), (newer, "")]:
                result = module.decide(27, [18, 22]*5, 50)
                self.assertEqual(result, (reason, 3.5))
                print("TEST", module.VERSION, "K =", module.K, "score =", result[1],
                      result[0] or "normal")


if __name__ == "__main__":
    unittest.main()
