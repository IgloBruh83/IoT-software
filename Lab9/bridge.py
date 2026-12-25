import json
import sqlite3
import time
import paho.mqtt.client as mqtt

from pc import ROOT, protocol
from protocol import TELEMETRY, ALERTS, STATUS, BROKER, PORT


def database(path):
    db = sqlite3.connect(path)
    db.executescript("""
        CREATE TABLE IF NOT EXISTS telemetry (
            ts INTEGER, seq INTEGER, pm25 REAL, noise REAL, temp REAL, humidity REAL,
            pm_alarm TEXT, noise_alarm TEXT, pm_score REAL, noise_score REAL,
            version TEXT, k REAL, eco INTEGER, alert INTEGER,
            PRIMARY KEY(ts, seq)
        );
        CREATE TABLE IF NOT EXISTS status (id INTEGER PRIMARY KEY, state TEXT, ts INTEGER);
    """)
    return db


def receive(db, crypto, topic, packet):
    now = int(time.time())
    if topic == STATUS:
        if packet not in (b"online", b"offline"):
            raise ValueError("invalid status")
        with db:
            db.execute("INSERT OR REPLACE INTO status VALUES (1,?,?)", (packet.decode(), now))
        return packet.decode()
    if topic not in (TELEMETRY, ALERTS):
        raise ValueError("unexpected topic")
    data = json.loads(crypto.unpack(topic, packet))
    if not isinstance(data, dict) or abs(now - data["ts"]) > 60:
        raise ValueError("invalid or stale sample")
    data["alert"] = int(topic == ALERTS)
    # Одне вимірювання може прийти і через alerts, і через telemetry.
    with db:
        db.execute("""
            INSERT INTO telemetry VALUES (
                :ts,:seq,:pm25,:noise,:temp,:humidity,:pm_alarm,:noise_alarm,
                :pm_score,:noise_score,:version,:k,:eco,:alert
            ) ON CONFLICT(ts,seq) DO UPDATE SET alert=max(alert, excluded.alert)
        """, data)
    return "HMAC OK " + str(data)


def main():
    crypto = protocol()
    db = database(ROOT / "telemetry.db")
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)

    def connected(client, userdata, flags, reason, properties):
        if reason.is_failure:
            print("MQTT REJECT", reason)
            return
        client.subscribe([(t.decode(), 1) for t in (STATUS, TELEMETRY, ALERTS)])
        print("MQTT OK", BROKER, PORT, "| SQLite", ROOT / "telemetry.db")

    def received(client, userdata, msg):
        try:
            print(msg.topic, receive(db, crypto, msg.topic.encode(), msg.payload))
        except (ValueError, TypeError, KeyError, sqlite3.Error) as error:
            print("REJECT", msg.topic, error)

    client.on_connect = connected
    client.on_message = received
    client.reconnect_delay_set(3, 25)
    client.connect_async(BROKER, PORT, 30)
    try:
        client.loop_forever(retry_first_connection=True)
    except KeyboardInterrupt:
        pass
    finally:
        client.disconnect()
        db.close()


if __name__ == "__main__":
    main()
