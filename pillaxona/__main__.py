"""Buyruq satri.

  python -m pillaxona live   --channel ID --key WRITE_KEY [--day 3]
      Real vaqt rejimi: har 5 s o'lchov, har 15 s ThingSpeak'ka bitta xabar.

  python -m pillaxona replay --channel ID --key WRITE_KEY --from-day 1 --to-day 35
      Mavsum simulyatsiyasini bulk_update orqali kanalga yuklash
      (har so'rovda <= 960 yozuv, so'rovlar orasida >= 15 s).
"""
import argparse
import time
from datetime import datetime, timezone

from .cloud import ThingSpeakClient
from .config import BULK_MAX, SAMPLE_PERIOD_S, WINDOW_S
from .gateway import Gateway, iso
from .sensors import Scenario, generate
from .validate import Reading

SEASON_START = datetime(2026, 4, 20, tzinfo=timezone.utc).timestamp()


class _Collector:
    """Gateway uchun "mijoz": xabarlarni yubormasdan yig'ib turadi (replay uchun)."""
    def __init__(self):
        self.rows = []

    def update(self, created_at, fields):
        self.rows.append({"created_at": created_at, **fields})
        return len(self.rows)

    def bulk_update(self, updates):
        self.rows.extend(updates)
        return True


def cmd_replay(a):
    data = generate(Scenario(), SEASON_START)
    col = _Collector()
    gw = Gateway(col, SEASON_START, persist=a.persist)
    for i in range(len(data["ts"])):
        if a.from_day <= data["day"][i] <= a.to_day:
            gw.ingest(Reading(float(data["ts"][i]), float(data["t"][i]),
                              float(data["h"][i]), float(data["co2"][i])))
    gw.flush()
    client = ThingSpeakClient(a.channel, a.key)
    rows = col.rows
    print(f"{len(rows)} ta xabar tayyor, {(len(rows) + BULK_MAX - 1) // BULK_MAX} ta bulk so'rov.")
    for k in range(0, len(rows), BULK_MAX):
        ok = client.bulk_update(rows[k:k + BULK_MAX])
        print(f"  {k // BULK_MAX + 1}-so'rov: {'OK' if ok else 'XATO'}")
        if k + BULK_MAX < len(rows):
            time.sleep(WINDOW_S + 1)


def cmd_live(a):
    data = generate(Scenario(), SEASON_START)
    client = ThingSpeakClient(a.channel, a.key)
    gw = Gateway(client, SEASON_START, persist=a.persist)
    i = int((a.day - 1) * 86400 // SAMPLE_PERIOD_S + a.hour * 3600 // SAMPLE_PERIOD_S)
    print("To'xtatish uchun Ctrl+C. Har 15 s da bitta xabar yuboriladi.")
    while i < len(data["ts"]):
        t0 = time.monotonic()
        r = Reading(time.time(), float(data["t"][i]), float(data["h"][i]), float(data["co2"][i]))
        sent_before = gw.stats.sent_direct + gw.stats.sent_bulk
        gw.start = time.time() - (a.day - 1) * 86400   # kunni simulyatsiyaga moslash
        gw.ingest(r)
        if gw.stats.sent_direct + gw.stats.sent_bulk > sent_before:
            print(f"{iso(r.ts)}  T={r.t:.1f}  H={r.h:.1f}  CO2={r.co2:.0f}"
                  f"  holat={gw.alerts.state}  navbat={len(gw.queue)}")
        i += 1
        time.sleep(max(0.0, SAMPLE_PERIOD_S - (time.monotonic() - t0)))


def main():
    p = argparse.ArgumentParser(prog="pillaxona")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("live", "replay"):
        s = sub.add_parser(name)
        s.add_argument("--channel", required=True)
        s.add_argument("--key", required=True, help="Write API Key")
        s.add_argument("--persist", type=int, default=3)
    sub.choices["live"].add_argument("--day", type=int, default=3)
    sub.choices["live"].add_argument("--hour", type=float, default=1.5)
    sub.choices["replay"].add_argument("--from-day", type=int, default=1)
    sub.choices["replay"].add_argument("--to-day", type=int, default=35)
    a = p.parse_args()
    {"live": cmd_live, "replay": cmd_replay}[a.cmd](a)


if __name__ == "__main__":
    main()
