"""Simulate an iSpindel posting to the relay (stdlib only).

    python scripts/fake_ispindel.py                       # one reading every 10 s
    python scripts/fake_ispindel.py --interval 2 --drop 0.2
"""
import argparse
import json
import random
import time
import urllib.request


def make_payload(name: str, interval: int, step: int) -> dict:
    rssi = round(-70 + 8 * random.uniform(-1, 1) - (15 if random.random() < 0.08 else 0))
    gravity = max(1.008, 1.050 - step * 0.0004)
    return {
        "name": name,
        "ID": 1234567,
        "token": "",
        "angle": round(25 + (gravity - 1) * 800 + random.uniform(-0.2, 0.2), 4),
        "temperature": round(19.5 + random.uniform(-0.3, 0.3), 2),
        "temp_units": "C",
        "battery": round(4.1 - step * 0.0005, 3),
        "gravity": round(gravity, 4),
        "interval": interval,
        "RSSI": rssi,
    }


def post(url: str, payload: dict) -> str:
    req = urllib.request.Request(url, data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=10) as resp:
        return f"HTTP {resp.status}"


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--url", default="http://127.0.0.1:8080/ispindel")
    p.add_argument("--name", default="iSpindel-Test")
    p.add_argument("--interval", type=float, default=10, help="seconds between posts")
    p.add_argument("--count", type=int, default=0, help="stop after N posts (0 = endless)")
    p.add_argument("--drop", type=float, default=0.0, help="probability to skip a post (simulates outages)")
    args = p.parse_args()

    step = 0
    while args.count == 0 or step < args.count:
        step += 1
        if random.random() < args.drop:
            print(f"#{step} dropped")
        else:
            payload = make_payload(args.name, round(args.interval), step)
            print(f"#{step} RSSI={payload['RSSI']} -> {post(args.url, payload)}")
        time.sleep(args.interval)


if __name__ == "__main__":
    main()
