"""SQLite scan cache and privacy-safe usage counts.

Nothing here holds a phone number or message text. The scan cache is keyed
by a SHA-256 of the URL and keeps only the verdict-relevant summary. Usage is
kept as per-day counts per verdict and language, plus one salted hash per
sender per day so unique users can be counted. A reply language someone
picked is kept against the same salted hash, until they send "auto".

Both expire: per-day sender hashes are folded into a plain daily count after
SENDER_DAYS, and a picked language is forgotten LANGUAGE_DAYS after it was last
used.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import sqlite3
import threading
import time
from collections import defaultdict, deque
from datetime import datetime, timezone
from pathlib import Path

CACHE_TTL = 6 * 3600
SENDER_DAYS = 30     # keep per-day sender hashes this long, then keep only the count
LANGUAGE_DAYS = 90   # forget a picked language this long after it was last used
SEEN_DAYS = 2        # Meta re-delivers a webhook for up to about a day
QUIZ_HOURS = 24      # a quiz round is forgotten after this, finished or not
DAY = 86400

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
CREATE TABLE IF NOT EXISTS bot_sender_counts (
    day   TEXT PRIMARY KEY,         -- days older than SENDER_DAYS: count only, no hashes
    count INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS bot_quiz (
    sender_hash TEXT PRIMARY KEY, -- keyed hash; the row is deleted when the round ends or after 24 hours
    audience    TEXT NOT NULL,
    items       TEXT NOT NULL,    -- lesson ids of this round, comma-separated
    position    INTEGER NOT NULL, -- questions answered so far
    score       INTEGER NOT NULL,
    started_at  REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS bot_quiz_counts (
    kind  TEXT NOT NULL,          -- started, finished (key = audience), answered, correct (key = lesson id)
    key   TEXT NOT NULL,
    count INTEGER NOT NULL,
    PRIMARY KEY (kind, key)
);
CREATE TABLE IF NOT EXISTS bot_category_days (
    day      TEXT NOT NULL,     -- YYYY-MM-DD (UTC)
    category TEXT NOT NULL,     -- see bot/trends.py CATEGORIES; never the message
    count    INTEGER NOT NULL,
    PRIMARY KEY (day, category)
);
CREATE TABLE IF NOT EXISTS bot_rate_hits (
    sender_hash TEXT NOT NULL,     -- same keyed hash; rows older than the window are deleted
    at          REAL NOT NULL      -- unix time of one message
);
CREATE INDEX IF NOT EXISTS bot_rate_hits_sender ON bot_rate_hits (sender_hash, at);
CREATE TABLE IF NOT EXISTS bot_seen_messages (
    id_hash TEXT PRIMARY KEY,      -- SHA-256 of the messaging platform's message id, cut short
    seen_at REAL NOT NULL          -- forgotten after SEEN_DAYS
);
CREATE TABLE IF NOT EXISTS bot_language_choice (
    sender_hash TEXT PRIMARY KEY,  -- same keyed hash as bot_senders
    language    TEXT NOT NULL,
    used_at     REAL NOT NULL DEFAULT 0  -- unix time it was picked or last used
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

    def __init__(self, path: str | Path, ttl: float = CACHE_TTL,
                 sender_days: int = SENDER_DAYS, language_days: int = LANGUAGE_DAYS) -> None:
        self.path = str(path)
        self.ttl = ttl
        self.sender_days = sender_days
        self.language_days = language_days
        with self._connect() as conn:
            # WAL: the webhook and background replies read and write at the same time. The bot is one
            # process on one host, which WAL needs; SHINEEYE_BOT_WAL=0 falls back to SQLite's default
            # journal if the file share ever misbehaves with WAL's shared-memory file.
            if os.environ.get("SHINEEYE_BOT_WAL", "1").strip() != "0":
                conn.execute("PRAGMA journal_mode=WAL")
            conn.executescript(SCHEMA)
            columns = {row[1] for row in conn.execute("PRAGMA table_info(bot_language_choice)")}
            if "used_at" not in columns:  # database from before expiry: start the clock now
                conn.execute("ALTER TABLE bot_language_choice ADD COLUMN used_at REAL NOT NULL DEFAULT 0")
            conn.execute("UPDATE bot_language_choice SET used_at = ? WHERE used_at = 0", (time.time(),))
        self.expire()

    def expire(self, now: float | None = None) -> None:
        """Fold old sender hashes into daily counts and forget unused language choices."""
        now = time.time() if now is None else now
        cutoff = datetime.fromtimestamp(now - self.sender_days * DAY, timezone.utc).strftime("%Y-%m-%d")
        with self._connect() as conn:
            conn.execute(
                """INSERT INTO bot_sender_counts (day, count)
                   SELECT day, COUNT(*) FROM bot_senders WHERE day < ? GROUP BY day
                   ON CONFLICT(day) DO UPDATE SET count = count + excluded.count""",
                (cutoff,),
            )
            conn.execute("DELETE FROM bot_senders WHERE day < ?", (cutoff,))
            conn.execute("DELETE FROM bot_language_choice WHERE used_at < ?", (now - self.language_days * DAY,))
            conn.execute("DELETE FROM bot_seen_messages WHERE seen_at < ?", (now - SEEN_DAYS * DAY,))
            conn.execute("DELETE FROM bot_rate_hits WHERE at < ?", (now - DAY,))
            conn.execute("DELETE FROM bot_quiz WHERE started_at < ?", (now - QUIZ_HOURS * 3600,))

    # --- "Spot the fake" quiz: one row per sender for 24 hours at most, and counts with no sender at all.

    def quiz_get(self, sender_hash: str, now: float | None = None) -> dict | None:
        now = time.time() if now is None else now
        with self._connect() as conn:
            row = conn.execute("SELECT audience, items, position, score, started_at FROM bot_quiz WHERE sender_hash = ?",
                               (sender_hash,)).fetchone()
        if row is None or row[4] < now - QUIZ_HOURS * 3600:
            return None
        return {"audience": row[0], "items": row[1].split(","), "position": row[2], "score": row[3]}

    def quiz_start(self, sender_hash: str, audience: str, items: list[str], now: float | None = None) -> None:
        now = time.time() if now is None else now
        with self._connect() as conn:
            conn.execute("INSERT OR REPLACE INTO bot_quiz VALUES (?, ?, ?, 0, 0, ?)",
                         (sender_hash, audience, ",".join(items), now))
        self.quiz_count("started", audience)

    def quiz_advance(self, sender_hash: str, position: int, score: int) -> None:
        with self._connect() as conn:
            conn.execute("UPDATE bot_quiz SET position = ?, score = ? WHERE sender_hash = ?", (position, score, sender_hash))

    def quiz_end(self, sender_hash: str) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM bot_quiz WHERE sender_hash = ?", (sender_hash,))

    def quiz_count(self, kind: str, key: str) -> None:
        with self._connect() as conn:
            conn.execute("INSERT INTO bot_quiz_counts VALUES (?, ?, 1) "
                         "ON CONFLICT(kind, key) DO UPDATE SET count = count + 1", (kind, key))

    def quiz_counts(self) -> list[tuple[str, str, int]]:
        with self._connect() as conn:
            return conn.execute("SELECT kind, key, count FROM bot_quiz_counts ORDER BY kind, key").fetchall()

    def first_time_seen(self, message_id: str, now: float | None = None) -> bool:
        """True the first time a message id arrives; False for a re-delivery (survives restarts)."""
        now = time.time() if now is None else now
        id_hash = hashlib.sha256(message_id.encode()).hexdigest()[:32]
        with self._connect() as conn:
            cur = conn.execute("INSERT OR IGNORE INTO bot_seen_messages VALUES (?, ?)", (id_hash, now))
            return cur.rowcount == 1

    def allow_hit(self, sender_hash: str, limit: int, window: float, now: float | None = None) -> bool:
        """Sliding-window rate limit kept in SQLite, so it survives restarts."""
        if limit <= 0:
            return True
        now = time.time() if now is None else now
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute("DELETE FROM bot_rate_hits WHERE sender_hash = ? AND at <= ?", (sender_hash, now - window))
            (count,) = conn.execute("SELECT COUNT(*) FROM bot_rate_hits WHERE sender_hash = ?", (sender_hash,)).fetchone()
            if count >= limit:
                return False
            conn.execute("INSERT INTO bot_rate_hits VALUES (?, ?)", (sender_hash, now))
            return True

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
        self.expire()
        with self._connect() as conn:
            conn.execute(
                """INSERT INTO bot_verdicts (day, verdict, language, count) VALUES (?, ?, ?, 1)
                   ON CONFLICT(day, verdict, language) DO UPDATE SET count = count + 1""",
                (day, verdict, language),
            )
            conn.execute("INSERT OR IGNORE INTO bot_senders (day, sender_hash) VALUES (?, ?)", (day, sender_hash))

    def get_language(self, sender_hash: str, now: float | None = None) -> str | None:
        """The picked language, if any; using it keeps it from expiring."""
        now = time.time() if now is None else now
        with self._connect() as conn:
            row = conn.execute(
                "SELECT language, used_at FROM bot_language_choice WHERE sender_hash = ?", (sender_hash,)
            ).fetchone()
            if row is None:
                return None
            if now - row[1] > self.language_days * DAY:
                conn.execute("DELETE FROM bot_language_choice WHERE sender_hash = ?", (sender_hash,))
                return None
            if now - row[1] > 3600:  # refresh at most hourly to keep writes down
                conn.execute("UPDATE bot_language_choice SET used_at = ? WHERE sender_hash = ?", (now, sender_hash))
        return row[0]

    def set_language(self, sender_hash: str, language: str | None, now: float | None = None) -> None:
        """Remember a picked reply language; None forgets it."""
        now = time.time() if now is None else now
        with self._connect() as conn:
            if language is None:
                conn.execute("DELETE FROM bot_language_choice WHERE sender_hash = ?", (sender_hash,))
            else:
                conn.execute("INSERT OR REPLACE INTO bot_language_choice (sender_hash, language, used_at) "
                             "VALUES (?, ?, ?)", (sender_hash, language, now))

    def record_categories(self, categories: list[str], day: str | None = None) -> None:
        day = day or today()
        with self._connect() as conn:
            conn.executemany(
                """INSERT INTO bot_category_days (day, category, count) VALUES (?, ?, 1)
                   ON CONFLICT(day, category) DO UPDATE SET count = count + 1""",
                [(day, c) for c in categories])

    def trend_rows(self) -> list[tuple[str, str, str, int]]:
        """(day, kind, key, count): categories, and verdicts summed over languages."""
        with self._connect() as conn:
            cats = conn.execute("SELECT day, 'category', category, count FROM bot_category_days").fetchall()
            verdicts = conn.execute("SELECT day, 'verdict', verdict, SUM(count) FROM bot_verdicts "
                                    "WHERE verdict NOT IN ('UNSUPPORTED', 'LANGUAGE', 'QUIZ') GROUP BY day, verdict").fetchall()
        return cats + verdicts

    def stats(self) -> dict:
        with self._connect() as conn:
            verdicts = conn.execute(
                "SELECT day, verdict, language, count FROM bot_verdicts ORDER BY day, verdict, language"
            ).fetchall()
            senders = conn.execute(
                """SELECT day, SUM(count) FROM (
                       SELECT day, count FROM bot_sender_counts
                       UNION ALL SELECT day, COUNT(*) FROM bot_senders GROUP BY day)
                   GROUP BY day ORDER BY day"""
            ).fetchall()
        return {
            "verdicts": [{"day": d, "verdict": v, "language": l, "count": c} for d, v, l, c in verdicts],
            "unique_senders": [{"day": d, "count": c} for d, c in senders],
        }


class PersistentRateLimiter:
    """Sliding window per hashed sender, kept in the bot's SQLite (survives restarts)."""

    def __init__(self, store: "BotStore", limit: int, window: float = 3600) -> None:
        self.store, self.limit, self.window = store, limit, window

    def allow(self, key: str, now: float | None = None) -> bool:
        return self.store.allow_hit(key, self.limit, self.window, now)


class RateLimiter:
    """In-memory sliding window per hashed sender (tests and tools; the bot uses PersistentRateLimiter)."""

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
