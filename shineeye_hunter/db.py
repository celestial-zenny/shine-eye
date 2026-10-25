"""SQLite storage for flagged domains."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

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
        self.conn = sqlite3.connect(str(path))
        self.conn.execute(SCHEMA)
        self.conn.commit()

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
        return row is not None and row[0] == seen_at.isoformat()

    def all(self) -> list[tuple[str, int, list[str], str]]:
        rows = self.conn.execute(
            "SELECT domain, score, reasons, first_seen FROM hits ORDER BY first_seen"
        ).fetchall()
        return [(d, s, json.loads(r), f) for d, s, r, f in rows]

    def close(self) -> None:
        self.conn.close()
