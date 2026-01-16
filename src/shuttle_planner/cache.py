from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path
from typing import Any


class SqliteTtlCache:
    def __init__(self, db_path: str, ttl_seconds: int):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.ttl_seconds = ttl_seconds
        self._init_db()

    def _init_db(self) -> None:
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS cache (
                  k TEXT PRIMARY KEY,
                  v TEXT NOT NULL,
                  expires_at INTEGER NOT NULL
                )
                """
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_cache_expires ON cache(expires_at)")

    def get_json(self, key: str) -> Any | None:
        now = int(time.time())
        with sqlite3.connect(self.db_path) as conn:
            row = conn.execute("SELECT v, expires_at FROM cache WHERE k = ?", (key,)).fetchone()
            if not row:
                return None
            v, expires_at = row
            if expires_at <= now:
                conn.execute("DELETE FROM cache WHERE k = ?", (key,))
                return None
            return json.loads(v)

    def set_json(self, key: str, value: Any) -> None:
        now = int(time.time())
        expires_at = now + self.ttl_seconds
        payload = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                "INSERT INTO cache(k, v, expires_at) VALUES(?, ?, ?) "
                "ON CONFLICT(k) DO UPDATE SET v = excluded.v, expires_at = excluded.expires_at",
                (key, payload, expires_at),
            )

    def purge_expired(self) -> int:
        now = int(time.time())
        with sqlite3.connect(self.db_path) as conn:
            cur = conn.execute("DELETE FROM cache WHERE expires_at <= ?", (now,))
            return cur.rowcount
