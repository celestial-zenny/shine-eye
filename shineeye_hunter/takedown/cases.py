"""Takedown cases: the human review decision and reporting status per site.

Stored in the same SQLite file as fingerprints, keyed by fingerprint id.
A pack is only produced for a site a named reviewer has confirmed.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

STATUSES = ("confirmed", "rejected", "reported", "down")
PACKABLE = {"confirmed", "reported", "down"}

SCHEMA = """
CREATE TABLE IF NOT EXISTS takedown_cases (
    fingerprint_id INTEGER PRIMARY KEY,
    status         TEXT NOT NULL,   -- confirmed, rejected, reported, down
    reviewer       TEXT NOT NULL,   -- team member who made the decision
    note           TEXT NOT NULL DEFAULT '',
    reviewed_at    TEXT NOT NULL,   -- when it was confirmed or rejected
    updated_at     TEXT NOT NULL,
    pack_path      TEXT,
    pack_sha256    TEXT
);
"""


@dataclass
class Case:
    fingerprint_id: int
    status: str
    reviewer: str
    note: str
    reviewed_at: str
    updated_at: str
    pack_path: str | None = None
    pack_sha256: str | None = None


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class CaseStore:
    def __init__(self, path: str | Path) -> None:
        self.conn = sqlite3.connect(str(path))
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    def get(self, fingerprint_id: int) -> Case | None:
        row = self.conn.execute("SELECT * FROM takedown_cases WHERE fingerprint_id = ?", (fingerprint_id,)).fetchone()
        return Case(**dict(row)) if row else None

    def all(self) -> dict[int, Case]:
        return {r["fingerprint_id"]: Case(**dict(r)) for r in self.conn.execute("SELECT * FROM takedown_cases")}

    def review(self, fingerprint_id: int, confirmed: bool, reviewer: str, note: str = "") -> Case:
        if not reviewer.strip():
            raise ValueError("a reviewer name is required")
        stamp = now()
        self.conn.execute(
            """INSERT INTO takedown_cases (fingerprint_id, status, reviewer, note, reviewed_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?)
               ON CONFLICT(fingerprint_id) DO UPDATE SET status = excluded.status, reviewer = excluded.reviewer,
                   note = excluded.note, reviewed_at = excluded.reviewed_at, updated_at = excluded.updated_at""",
            (fingerprint_id, "confirmed" if confirmed else "rejected", reviewer.strip(), note, stamp, stamp),
        )
        self.conn.commit()
        return self.get(fingerprint_id)

    def set_status(self, fingerprint_id: int, status: str, note: str | None = None) -> Case:
        case = self.get(fingerprint_id)
        if case is None or case.status == "rejected":
            raise ValueError(f"site #{fingerprint_id} has not been confirmed by a reviewer")
        if status not in ("reported", "down"):
            raise ValueError("status must be 'reported' or 'down'")
        self.conn.execute(
            "UPDATE takedown_cases SET status = ?, note = COALESCE(?, note), updated_at = ? WHERE fingerprint_id = ?",
            (status, note, now(), fingerprint_id),
        )
        self.conn.commit()
        return self.get(fingerprint_id)

    def set_pack(self, fingerprint_id: int, path: str, sha256: str) -> None:
        self.conn.execute("UPDATE takedown_cases SET pack_path = ?, pack_sha256 = ?, updated_at = ? WHERE fingerprint_id = ?",
                          (path, sha256, now(), fingerprint_id))
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()
