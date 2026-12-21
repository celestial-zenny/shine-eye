"""SQLite storage for flagged domains."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

from shineeye_hunter.ledger import Ledger
from shineeye_hunter.scorer import ScoreResult

SCHEMA = """
CREATE TABLE IF NOT EXISTS hits (
    domain     TEXT PRIMARY KEY,
    score      INTEGER NOT NULL,
    reasons    TEXT NOT NULL,
    first_seen TEXT NOT NULL
)
"""


class HitStore:
    def __init__(self, path: str | Path = "shineeye_hits.db") -> None:
        self.conn = sqlite3.connect(str(path), timeout=30)
        self.conn.execute(SCHEMA)
        self.conn.commit()
        self.ledger = Ledger(self.conn)

    def save(self, result: ScoreResult, seen_at: datetime | None = None) -> bool:
        """Insert a hit. Returns True if the domain was not stored before.

        A domain seen again keeps its first_seen; its score and reasons are
        updated only if the new score is higher.
        """
        seen_at = seen_at or datetime.now(timezone.utc)
        cur = self.conn.execute(
            """
            INSERT INTO hits (domain, score, reasons, first_seen)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(domain) DO UPDATE SET
                score = excluded.score,
                reasons = excluded.reasons
            WHERE excluded.score > hits.score
            RETURNING first_seen
            """,
            (result.domain, result.score, json.dumps(result.reasons), seen_at.isoformat()),
        )
        row = cur.fetchone()
        self.conn.commit()
        new = row is not None and row[0] == seen_at.isoformat()
        if new:
            self.ledger.append("flag", result.domain, {"score": result.score})
        return new

    def all(self) -> list[tuple[str, int, list[str], str]]:
        rows = self.conn.execute(
            "SELECT domain, score, reasons, first_seen FROM hits ORDER BY first_seen"
        ).fetchall()
        return [(d, s, json.loads(r), f) for d, s, r, f in rows]

    def close(self) -> None:
        self.conn.close()


# ---- Daily totals for the dashboard's stats strip -------------------------------------------
# Only counts are kept: how many addresses were checked and the highest score each day.
# Addresses below the flag threshold are not stored, so nothing here names a website.

WAT = timezone(timedelta(hours=1))  # Nigeria has no daylight saving time

STATS_SCHEMA = """
CREATE TABLE IF NOT EXISTS hunter_days (
    day        TEXT PRIMARY KEY,   -- YYYY-MM-DD in West Africa Time
    checked    INTEGER NOT NULL,
    top_score  INTEGER NOT NULL,
    last_seen  TEXT NOT NULL       -- UTC ISO time of the newest address counted
)
"""


class DayStats:
    """Counts checked addresses in memory and adds them to SQLite now and then.

    Writing once a minute instead of once per address keeps the load off the
    network share the database lives on in Azure.
    """

    def __init__(self, conn: sqlite3.Connection, flush_every: float = 60.0) -> None:
        self.conn = conn
        self.conn.execute(STATS_SCHEMA)
        self.conn.commit()
        self.flush_every = flush_every
        self._pending: dict[str, list] = {}  # day -> [checked, top_score, last_seen]
        self._last_flush: datetime | None = None

    def add(self, score: int, at: datetime | None = None) -> None:
        at = at or datetime.now(timezone.utc)
        day = at.astimezone(WAT).date().isoformat()
        entry = self._pending.setdefault(day, [0, 0, at])
        entry[0] += 1
        entry[1] = max(entry[1], score)
        entry[2] = max(entry[2], at)
        if self._last_flush is None:
            self._last_flush = at
        elif (at - self._last_flush).total_seconds() >= self.flush_every:
            self.flush(at)

    def flush(self, at: datetime | None = None) -> None:
        self._last_flush = at or datetime.now(timezone.utc)
        if not self._pending:
            return
        self.conn.executemany(
            """
            INSERT INTO hunter_days (day, checked, top_score, last_seen) VALUES (?, ?, ?, ?)
            ON CONFLICT(day) DO UPDATE SET
                checked = hunter_days.checked + excluded.checked,
                top_score = MAX(hunter_days.top_score, excluded.top_score),
                last_seen = MAX(hunter_days.last_seen, excluded.last_seen)
            """,
            [(day, n, top, seen.astimezone(timezone.utc).isoformat(timespec="seconds"))
             for day, (n, top, seen) in self._pending.items()],
        )
        self.conn.commit()
        self._pending.clear()


def read_day_stats(conn: sqlite3.Connection, days: int = 7) -> list[dict]:
    """The newest ``days`` rows of hunter_days, newest first; empty if the hunter never ran here."""
    exists = conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'hunter_days'").fetchone()
    if not exists:
        return []
    rows = conn.execute(
        "SELECT day, checked, top_score, last_seen FROM hunter_days ORDER BY day DESC LIMIT ?", (days,)
    ).fetchall()
    return [{"day": d, "checked": c, "top_score": t, "last_seen": s} for d, c, t, s in rows]


# ---- Dismissed hits: flagged addresses a team member reviewed and found not to be fakes ------
# The hit itself stays in `hits` (so a restore is possible and the record is complete); sync
# leaves dismissed addresses off the public dashboard. Reviewer names and notes stay local.

DISMISS_SCHEMA = """
CREATE TABLE IF NOT EXISTS dismissed_hits (
    domain        TEXT PRIMARY KEY,
    reviewer      TEXT NOT NULL,
    note          TEXT NOT NULL,
    dismissed_at  TEXT NOT NULL
)
"""


def canonical_domain(domain: str) -> str:
    """Lower case, no trailing dot, and punycode (xn--) labels shown as Unicode, as the hunter stores them."""
    domain = domain.strip().strip(".").lower()
    if domain.isascii() and "xn--" in domain:
        try:
            return domain.encode("ascii").decode("idna")
        except UnicodeError:
            return domain
    return domain


def punycode(domain: str) -> str:
    """ASCII form of ``domain`` for typing in a terminal; ``domain`` itself if it can't be encoded."""
    try:
        return domain.encode("idna").decode("ascii")
    except UnicodeError:
        return domain


class Dismissals:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn
        self.conn.execute(DISMISS_SCHEMA)
        self.conn.commit()
        self.ledger = Ledger(conn)

    def _pseudonym(self, reviewer: str) -> str:
        from shineeye_hunter.ledger.hooks import db_path
        from shineeye_hunter.ledger.reviewers import pseudonym

        return pseudonym(db_path(self.conn) or "shineeye_hits.db", reviewer)

    def dismiss(self, domain: str, reviewer: str, note: str, at: datetime | None = None) -> str:
        domain = canonical_domain(domain)
        at = at or datetime.now(timezone.utc)
        self.conn.execute(
            """
            INSERT INTO dismissed_hits (domain, reviewer, note, dismissed_at) VALUES (?, ?, ?, ?)
            ON CONFLICT(domain) DO UPDATE SET
                reviewer = excluded.reviewer, note = excluded.note, dismissed_at = excluded.dismissed_at
            """,
            (domain, reviewer.strip(), note.strip(), at.isoformat(timespec="seconds")),
        )
        self.conn.commit()
        self.ledger.append("dismiss", domain, {"reviewer": self._pseudonym(reviewer)})  # the note stays local
        return domain

    def restore(self, domain: str) -> bool:
        domain = canonical_domain(domain)
        cur = self.conn.execute("DELETE FROM dismissed_hits WHERE domain = ?", (domain,))
        self.conn.commit()
        if cur.rowcount > 0:
            self.ledger.append("restore", domain, {})
        return cur.rowcount > 0

    def all(self) -> dict[str, dict]:
        rows = self.conn.execute("SELECT domain, reviewer, note, dismissed_at FROM dismissed_hits").fetchall()
        return {d: {"reviewer": r, "note": n, "dismissed_at": t} for d, r, n, t in rows}


def read_dismissed(conn: sqlite3.Connection) -> set[str]:
    """Dismissed domains; empty if nobody has dismissed one in this database."""
    exists = conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'dismissed_hits'").fetchone()
    if not exists:
        return set()
    return {d for (d,) in conn.execute("SELECT domain FROM dismissed_hits")}
