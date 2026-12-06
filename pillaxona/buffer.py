"""Internet uzilganda xabarlarni yo'qotmaslik uchun "saqla va uzat" navbati.

Navbat shlyuz (gateway) qurilmasidagi SQLite faylida turadi, shuning uchun
qurilma qayta yoqilsa ham xabarlar saqlanib qoladi.
"""
import json
import sqlite3


class OutboxQueue:
    def __init__(self, path: str = ":memory:"):
        self.db = sqlite3.connect(path)
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS outbox ("
            " id INTEGER PRIMARY KEY AUTOINCREMENT,"
            " created_at TEXT NOT NULL,"
            " payload TEXT NOT NULL)")
        self.db.commit()

    def push(self, created_at: str, fields: dict) -> None:
        self.db.execute("INSERT INTO outbox(created_at, payload) VALUES (?, ?)",
                        (created_at, json.dumps(fields)))
        self.db.commit()

    def peek(self, limit: int) -> list[tuple[int, str, dict]]:
        rows = self.db.execute(
            "SELECT id, created_at, payload FROM outbox ORDER BY id LIMIT ?", (limit,))
        return [(i, c, json.loads(p)) for i, c, p in rows]

    def ack(self, ids: list[int]) -> None:
        if ids:
            self.db.executemany("DELETE FROM outbox WHERE id = ?", [(i,) for i in ids])
            self.db.commit()

    def __len__(self) -> int:
        return self.db.execute("SELECT COUNT(*) FROM outbox").fetchone()[0]
