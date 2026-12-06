"""Chekka shlyuz: tekshirish -> 15 s oyna -> holat baholash -> bulutga uzatish."""
import urllib.error
from dataclasses import dataclass, field
from datetime import datetime, timezone

from .buffer import OutboxQueue
from .cloud import ThingSpeakClient
from .config import BULK_MAX, WINDOW_S, instar_index
from .rules import AlertEngine, classify
from .validate import Reading, Validator


def iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


@dataclass
class Stats:
    samples: int = 0
    rejected: int = 0
    reject_reasons: dict = field(default_factory=dict)
    windows: int = 0
    sent_direct: int = 0
    sent_bulk: int = 0
    bulk_calls: int = 0
    rate_limited: int = 0
    lost: int = 0
    max_queue: int = 0
    transitions: list = field(default_factory=list)   # (ts, eski, yangi, sabablar)


class Gateway:
    def __init__(self, client: ThingSpeakClient, season_start_ts: float,
                 persist: int = 3, use_buffer: bool = True, queue_path: str = ":memory:"):
        self.client = client
        self.start = season_start_ts
        self.validator = Validator()
        self.alerts = AlertEngine(persist=persist)
        self.use_buffer = use_buffer
        self.queue = OutboxQueue(queue_path)
        self.stats = Stats()
        self._win = None
        self._acc = []
        self._rej_in_win = 0

    # -------------------------------------------------------------- kirish
    def ingest(self, r: Reading, link_up: bool = True) -> None:
        self.stats.samples += 1
        w = int(r.ts // WINDOW_S)
        if self._win is not None and w > self._win:
            self._close_window(link_up)
        if self._win is None or w > self._win:
            self._win = w
        v = self.validator.check(r)
        if v.ok:
            self._acc.append(r)
        else:
            self.stats.rejected += 1
            self._rej_in_win += 1
            key = v.reason.split(":")[-1].strip()
            self.stats.reject_reasons[key] = self.stats.reject_reasons.get(key, 0) + 1

    def flush(self, link_up: bool = True) -> None:
        if self._win is not None:
            self._close_window(link_up)
            self._win = None

    # -------------------------------------------------------------- oyna
    def _close_window(self, link_up: bool) -> None:
        acc, rej = self._acc, self._rej_in_win
        self._acc, self._rej_in_win = [], 0
        if not acc:
            return
        self.stats.windows += 1
        ts = self._win * WINDOW_S
        dayf = (ts - self.start) / 86400 + 1
        day = int(dayf)
        t = sum(x.t for x in acc) / len(acc)
        h = sum(x.h for x in acc) / len(acc)
        c = sum(x.co2 for x in acc) / len(acc)
        level, why = classify(dayf, t, h, c)
        before = self.alerts.state
        state, changed = self.alerts.update(level)
        if changed:
            self.stats.transitions.append((ts, before, state, why))
        fields = {"field1": round(t, 2), "field2": round(h, 1), "field3": round(c),
                  "field4": instar_index(day), "field5": state,
                  "field6": len(acc), "field7": rej, "field8": len(self.queue)}
        self._send(iso(ts), fields, link_up)

    # -------------------------------------------------------------- uzatish
    def _send(self, created_at: str, fields: dict, link_up: bool) -> None:
        if not link_up:
            return self._defer(created_at, fields)
        if len(self.queue) == 0 or not self.use_buffer:
            try:
                entry = self.client.update(created_at, fields)
            except (urllib.error.URLError, OSError):
                return self._defer(created_at, fields)
            if entry > 0:
                self.stats.sent_direct += 1
            else:
                self.stats.rate_limited += 1
                self._defer(created_at, fields)
            return
        # Navbat bo'sh emas: yangi xabar navbat oxiriga qo'yiladi va
        # to'plangan xabarlar bitta bulk so'rov bilan yuboriladi.
        self.queue.push(created_at, fields)
        self.stats.max_queue = max(self.stats.max_queue, len(self.queue))
        batch = self.queue.peek(BULK_MAX)
        try:
            ok = self.client.bulk_update([{"created_at": c, **f} for _, c, f in batch])
        except (urllib.error.URLError, OSError):
            return
        if ok:
            self.queue.ack([i for i, _, _ in batch])
            self.stats.sent_bulk += len(batch)
            self.stats.bulk_calls += 1

    def _defer(self, created_at: str, fields: dict) -> None:
        if self.use_buffer:
            self.queue.push(created_at, fields)
            self.stats.max_queue = max(self.stats.max_queue, len(self.queue))
        else:
            self.stats.lost += 1
