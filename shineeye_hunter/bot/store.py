"""SQLite scan cache and privacy-safe usage counts.

Nothing here holds a phone number or message text. The scan cache is keyed
by a SHA-256 of the URL and keeps only the verdict-relevant summary. Usage is
kept as per-day counts per verdict and language, plus one salted hash per
sender per day so unique users can be counted. A reply language someone
picked is kept against the same salted hash, and only until they send "auto".
"""

from __future__ import annotations

import hashlib
import hmac
import json
import sqlite3
import threading
import time
from collections import defaultdict, deque
from datetime import datetime, timezone
from pathlib import Path

CACHE_TTL = 6 * 3600

SCHEMA = """
CREATE TABLE IF NOT EXISTS bot_scan_cache (
    url_hash   TEXT PRIMARY KEY,
    summary    TEXT NOT NULL,   -- JSON, no URL
    scanned_at REAL NOT NULL    -- unix time
);
CREATE TABLE IF NOT EXISTS bot_verdicts (
    day      TEXT NOT NULL,     -- YYYY-MM-DD (UTC)
    verdict  TEXT NOT NULL,
    language TEXT NOT NULL,
    count    INTEGER NOT NULL,
    PRIMARY KEY (day, verdict, language)
);
CREATE TABLE IF NOT EXISTS bot_senders (
    day         TEXT NOT NULL,
    sender_hash TEXT NOT NULL,  -- HMAC-SHA256(salt, sender), truncated
    PRIMARY KEY (day, sender_hash)
);
CREATE TABLE IF NOT EXISTS bot_language_choice (
    sender_hash TEXT PRIMARY KEY,  -- same keyed hash as bot_senders
    language    TEXT NOT NULL
);
"""


def url_hash(url: str) -> str:
    return hashlib.sha256(url.strip().encode("utf-8")).hexdigest()


def hash_sender(sender: str, salt: bytes) -> str:
    """Keyed hash: a plain SHA-256 of a phone number is easy to brute-force."""
    return hmac.new(salt, sender.encode("utf-8"), hashlib.sha256).hexdigest()[:16]


def today() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


class BotStore:
    """One short-lived connection per call, so it is safe from worker threads."""

    def __init__(self, path: str | Path, ttl: float = CACHE_TTL) -> None:
        self.path = str(path)
        self.ttl = ttl
        with self._connect() as conn:
            conn.executescript(SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path, timeout=10)

    def get_scan(self, url: str, now: float | None = None) -> dict | None:
        now = time.time() if now is None else now
        with self._connect() as conn:
            row = conn.execute(
                "SELECT summary, scanned_at FROM bot_scan_cache WHERE url_hash = ?", (url_hash(url),)
            ).fetchone()
        if row is None or now - row[1] > self.ttl:
            return None
        return json.loads(row[0])

    def put_scan(self, url: str, summary: dict, now: float | None = None) -> None:
        now = time.time() if now is None else now
        with self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO bot_scan_cache (url_hash, summary, scanned_at) VALUES (?, ?, ?)",
                (url_hash(url), json.dumps(summary), now),
            )
            conn.execute("DELETE FROM bot_scan_cache WHERE scanned_at < ?", (now - self.ttl,))

    def record(self, sender_hash: str, verdict: str, language: str, day: str | None = None) -> None:
        day = day or today()
        with self._connect() as conn:
            conn.execute(
                """INSERT INTO bot_verdicts (day, verdict, language, count) VALUES (?, ?, ?, 1)
                   ON CONFLICT(day, verdict, language) DO UPDATE SET count = count + 1""",
                (day, verdict, language),
            )
            conn.execute("INSERT OR IGNORE INTO bot_senders (day, sender_hash) VALUES (?, ?)", (day, sender_hash))

    def get_language(self, sender_hash: str) -> str | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT language FROM bot_language_choice WHERE sender_hash = ?", (sender_hash,)
            ).fetchone()
        return row[0] if row else None

    def set_language(self, sender_hash: str, language: str | None) -> None:
        """Remember a picked reply language; None forgets it."""
        with self._connect() as conn:
            if language is None:
                conn.execute("DELETE FROM bot_language_choice WHERE sender_hash = ?", (sender_hash,))
            else:
                conn.execute("INSERT OR REPLACE INTO bot_language_choice (sender_hash, language) VALUES (?, ?)",
                             (sender_hash, language))

    def stats(self) -> dict:
        with self._connect() as conn:
            verdicts = conn.execute(
                "SELECT day, verdict, language, count FROM bot_verdicts ORDER BY day, verdict, language"
            ).fetchall()
            senders = conn.execute(
                "SELECT day, COUNT(*) FROM bot_senders GROUP BY day ORDER BY day"
            ).fetchall()
        return {
            "verdicts": [{"day": d, "verdict": v, "language": l, "count": c} for d, v, l, c in verdicts],
            "unique_senders": [{"day": d, "count": c} for d, c in senders],
        }


class RateLimiter:
    """In-memory sliding window per hashed sender."""

    MAX_KEYS = 50_000

    def __init__(self, limit: int, window: float = 3600) -> None:
        self.limit = limit
        self.window = window
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def _prune(self, now: float) -> None:
        for key in [k for k, hits in self._hits.items() if not hits or now - hits[-1] > self.window]:
            del self._hits[key]

    def allow(self, key: str, now: float | None = None) -> bool:
        if self.limit <= 0:
            return True
        now = time.monotonic() if now is None else now
        with self._lock:
            if len(self._hits) > self.MAX_KEYS:
                self._prune(now)
            hits = self._hits[key]
            while hits and now - hits[0] > self.window:
                hits.popleft()
            if len(hits) >= self.limit:
                return False
            hits.append(now)
            return True
