"""Bulut bilan aloqa: ThingSpeak REST API mijoz va uning lokal emulyatori.

Mijoz faqat Python standart kutubxonasidan foydalanadi (qo'shimcha paket shart emas).
Emulyator ThingSpeak'ning uchta endpointini takrorlaydi va avtomatik testlarda,
tajribalarda hamda internet yo'q paytda ishlatiladi.
"""
import json
import sqlite3
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .config import BULK_MAX

FIELD_KEYS = [f"field{i}" for i in range(1, 9)]


class ThingSpeakClient:
    def __init__(self, channel_id: str, write_key: str,
                 base_url: str = "https://api.thingspeak.com", timeout: float = 10.0):
        self.channel_id = str(channel_id)
        self.write_key = write_key
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def update(self, created_at: str, fields: dict) -> int:
        """Bitta yozuv. Yozuv raqamini, limitga tushsa 0 ni qaytaradi."""
        params = {"api_key": self.write_key, "created_at": created_at}
        params.update({k: v for k, v in fields.items() if k in FIELD_KEYS})
        data = urllib.parse.urlencode(params).encode()
        with urllib.request.urlopen(f"{self.base_url}/update", data=data,
                                    timeout=self.timeout) as resp:
            return int(resp.read().decode().strip() or 0)

    def bulk_update(self, updates: list[dict]) -> bool:
        """Bir so'rovda ko'p yozuv (bepul akkauntda <= 960 ta)."""
        if len(updates) > BULK_MAX:
            raise ValueError(f"bulk_update {BULK_MAX} tadan ko'p yozuvni qabul qilmaydi")
        body = json.dumps({"write_api_key": self.write_key, "updates": updates}).encode()
        req = urllib.request.Request(
            f"{self.base_url}/channels/{self.channel_id}/bulk_update.json",
            data=body, headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                return bool(json.loads(resp.read()).get("success"))
        except urllib.error.HTTPError:
            return False


# ----------------------------------------------------------------- emulyator
class CloudStore:
    """Bulut tomonidagi vaqt qatori ombori (kanal lentasi)."""

    def __init__(self, path: str = ":memory:"):
        self.lock = threading.Lock()
        self.db = sqlite3.connect(path, check_same_thread=False)
        cols = ", ".join(f"{k} REAL" for k in FIELD_KEYS)
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS feeds (entry_id INTEGER PRIMARY KEY AUTOINCREMENT,"
            f" channel_id TEXT NOT NULL, created_at TEXT NOT NULL, {cols})")
        self.db.execute("CREATE INDEX IF NOT EXISTS ix_feeds_time ON feeds(channel_id, created_at)")
        self.db.commit()

    def insert_many(self, channel_id: str, rows: list[dict]) -> int:
        with self.lock:
            cur = self.db.executemany(
                f"INSERT INTO feeds(channel_id, created_at, {', '.join(FIELD_KEYS)})"
                f" VALUES (?, ?, {', '.join('?' * 8)})",
                [(channel_id, r["created_at"], *[_num(r.get(k)) for k in FIELD_KEYS])
                 for r in rows])
            self.db.commit()
            return self.db.execute("SELECT MAX(entry_id) FROM feeds").fetchone()[0]

    def feeds(self, channel_id: str, results: int = 100) -> list[dict]:
        with self.lock:
            rows = self.db.execute(
                f"SELECT entry_id, created_at, {', '.join(FIELD_KEYS)} FROM feeds"
                " WHERE channel_id = ? ORDER BY created_at DESC, entry_id DESC LIMIT ?",
                (channel_id, results)).fetchall()
        keys = ["entry_id", "created_at", *FIELD_KEYS]
        return [dict(zip(keys, r)) for r in reversed(rows)]

    def count(self) -> int:
        with self.lock:
            return self.db.execute("SELECT COUNT(*) FROM feeds").fetchone()[0]


def _num(v):
    try:
        return None if v is None else float(v)
    except (TypeError, ValueError):
        return None


class LocalThingSpeak:
    """ThingSpeak API'sining lokal emulyatori (update, bulk_update, feeds)."""

    def __init__(self, write_key: str = "TESTKEY", channel_id: str = "1",
                 min_interval: float = 15.0, store: CloudStore | None = None):
        self.write_key, self.channel_id = write_key, channel_id
        self.min_interval = min_interval
        self.store = store or CloudStore()
        self._last_write = -1e18
        self._lock = threading.Lock()
        self.rejected = 0
        handler = self._make_handler()
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        self._thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    def __enter__(self):
        self._thread.start()
        return self

    def __exit__(self, *exc):
        self.httpd.shutdown()
        self.httpd.server_close()

    def _rate_ok(self) -> bool:
        with self._lock:
            now = time.monotonic()
            if now - self._last_write < self.min_interval:
                self.rejected += 1
                return False
            self._last_write = now
            return True

    def _make_handler(self):
        emu = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _send(self, code, body, ctype="text/plain"):
                raw = body.encode() if isinstance(body, str) else body
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def do_POST(self):
                length = int(self.headers.get("Content-Length", 0))
                raw = self.rfile.read(length)
                path = urllib.parse.urlparse(self.path).path
                if path == "/update":
                    q = {k: v[0] for k, v in urllib.parse.parse_qs(raw.decode()).items()}
                    if q.get("api_key") != emu.write_key:
                        return self._send(401, "0")
                    if not emu._rate_ok():
                        return self._send(200, "0")   # ThingSpeak ham 200 va "0" qaytaradi
                    entry = emu.store.insert_many(emu.channel_id, [q])
                    return self._send(200, str(entry))
                if path == f"/channels/{emu.channel_id}/bulk_update.json":
                    body = json.loads(raw or b"{}")
                    if body.get("write_api_key") != emu.write_key:
                        return self._send(401, '{"success":false}', "application/json")
                    updates = body.get("updates", [])
                    if not updates or len(updates) > BULK_MAX:
                        return self._send(400, '{"success":false}', "application/json")
                    if not emu._rate_ok():
                        return self._send(429, '{"success":false}', "application/json")
                    emu.store.insert_many(emu.channel_id, updates)
                    return self._send(202, '{"success":true}', "application/json")
                return self._send(404, "not found")

            def do_GET(self):
                u = urllib.parse.urlparse(self.path)
                if u.path == f"/channels/{emu.channel_id}/feeds.json":
                    q = urllib.parse.parse_qs(u.query)
                    n = int(q.get("results", ["100"])[0])
                    feeds = emu.store.feeds(emu.channel_id, n)
                    return self._send(200, json.dumps({"feeds": feeds}), "application/json")
                return self._send(404, "not found")

        return Handler
