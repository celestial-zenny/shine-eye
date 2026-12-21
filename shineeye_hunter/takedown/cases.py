"""Takedown cases: the human review decision and reporting status per site.

Stored in the same SQLite file as fingerprints, keyed by fingerprint id.
A pack is only produced for a site a named reviewer has confirmed.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from shineeye_hunter.ledger import Ledger
from shineeye_hunter.ledger.reviewers import pseudonym

STATUSES = ("pending", "confirmed", "rejected", "reported", "down")
PACKABLE = {"confirmed", "reported", "down"}
# Two-person rule: a site is "confirmed fake" only after two different reviewers confirm it. One
# confirmation leaves it "pending" ("1 of 2"). Any single reviewer can reject it.
REQUIRED_CONFIRMATIONS = 2

SCHEMA = """
CREATE TABLE IF NOT EXISTS takedown_cases (
    fingerprint_id INTEGER PRIMARY KEY,
    status         TEXT NOT NULL,   -- pending (1 of 2), confirmed, rejected, reported, down
    reviewer       TEXT NOT NULL,   -- pseudonym (R1, R2...) of the latest reviewer; names stay local
    note           TEXT NOT NULL DEFAULT '',
    reviewed_at    TEXT NOT NULL,   -- when it was confirmed or rejected
    updated_at     TEXT NOT NULL,
    pack_path      TEXT,
    pack_sha256    TEXT
);
CREATE TABLE IF NOT EXISTS takedown_confirmations (
    fingerprint_id INTEGER NOT NULL,
    reviewer       TEXT NOT NULL,   -- pseudonym
    confirmed_at   TEXT NOT NULL,
    PRIMARY KEY (fingerprint_id, reviewer)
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
    confirmed_by: tuple[str, ...] = ()

    @property
    def confirmations(self) -> int:
        return len(self.confirmed_by)

    @property
    def progress(self) -> str:
        """"1 of 2" while pending; the status otherwise."""
        return f"{self.confirmations} of {REQUIRED_CONFIRMATIONS}" if self.status == "pending" else self.status


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class CaseStore:
    def __init__(self, path: str | Path) -> None:
        self.path = path
        self.conn = sqlite3.connect(str(path), timeout=30)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        self.conn.commit()
        self.ledger = Ledger(sqlite3.connect(str(path), timeout=30))
        self._apply_two_person_rule()

    def _apply_two_person_rule(self) -> None:
        """Cases confirmed by one person before the two-person rule go back to "pending" (1 of 2).
        Sites already reported or taken down keep their status: that already happened."""
        old = self.conn.execute(
            """SELECT c.fingerprint_id, c.reviewer, c.reviewed_at FROM takedown_cases c
               WHERE c.status = 'confirmed' AND (SELECT COUNT(*) FROM takedown_confirmations t
                                                 WHERE t.fingerprint_id = c.fingerprint_id) < ?""",
            (REQUIRED_CONFIRMATIONS,)).fetchall()
        for row in old:
            self.conn.execute("INSERT OR IGNORE INTO takedown_confirmations VALUES (?, ?, ?)",
                              (row["fingerprint_id"], row["reviewer"], row["reviewed_at"]))
            self.conn.execute("UPDATE takedown_cases SET status = 'pending', updated_at = ? WHERE fingerprint_id = ?",
                              (now(), row["fingerprint_id"]))
            self.conn.commit()
            self.ledger.append("takedown_status", f"site:{row['fingerprint_id']}",
                               {"status": "pending", "why": "two-person rule"})

    def _confirmed_by(self, fingerprint_id: int) -> tuple[str, ...]:
        return tuple(r[0] for r in self.conn.execute(
            "SELECT reviewer FROM takedown_confirmations WHERE fingerprint_id = ? ORDER BY confirmed_at, reviewer",
            (fingerprint_id,)))

    def get(self, fingerprint_id: int) -> Case | None:
        row = self.conn.execute("SELECT * FROM takedown_cases WHERE fingerprint_id = ?", (fingerprint_id,)).fetchone()
        return Case(**dict(row), confirmed_by=self._confirmed_by(fingerprint_id)) if row else None

    def all(self) -> dict[int, Case]:
        return {r["fingerprint_id"]: Case(**dict(r), confirmed_by=self._confirmed_by(r["fingerprint_id"]))
                for r in self.conn.execute("SELECT * FROM takedown_cases")}

    def review(self, fingerprint_id: int, confirmed: bool, reviewer: str, note: str = "") -> Case:
        if not reviewer.strip():
            raise ValueError("a reviewer name is required")
        reviewer = pseudonym(self.path, reviewer)  # packs and the ledger show R1, never a name
        stamp = now()
        case = self.get(fingerprint_id)
        if confirmed:
            if case and case.status != "rejected" and reviewer in case.confirmed_by:
                raise ValueError(f"{reviewer} has already confirmed site #{fingerprint_id}; "
                                 "a second, different reviewer must confirm it")
            if case and case.status == "rejected":  # a fresh start after a rejection
                self.conn.execute("DELETE FROM takedown_confirmations WHERE fingerprint_id = ?", (fingerprint_id,))
            self.conn.execute("INSERT INTO takedown_confirmations VALUES (?, ?, ?)", (fingerprint_id, reviewer, stamp))
            count = len(self._confirmed_by(fingerprint_id))
            status = "confirmed" if count >= REQUIRED_CONFIRMATIONS else "pending"
            if case and case.status in ("reported", "down"):
                status = case.status
        else:
            self.conn.execute("DELETE FROM takedown_confirmations WHERE fingerprint_id = ?", (fingerprint_id,))
            count, status = 0, "rejected"
        self.conn.execute(
            """INSERT INTO takedown_cases (fingerprint_id, status, reviewer, note, reviewed_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?)
               ON CONFLICT(fingerprint_id) DO UPDATE SET status = excluded.status, reviewer = excluded.reviewer,
                   note = excluded.note, reviewed_at = excluded.reviewed_at, updated_at = excluded.updated_at""",
            (fingerprint_id, status, reviewer, note, stamp, stamp),
        )
        self.conn.commit()
        self.ledger.append("review_confirm" if confirmed else "review_reject", f"site:{fingerprint_id}",
                           {"reviewer": reviewer, "confirmations": count})
        return self.get(fingerprint_id)

    def set_status(self, fingerprint_id: int, status: str, note: str | None = None) -> Case:
        case = self.get(fingerprint_id)
        if case is None or case.status not in PACKABLE:
            raise ValueError(f"site #{fingerprint_id} has not been confirmed by two reviewers"
                             + (f" ({case.progress})" if case and case.status == "pending" else ""))
        if status not in ("reported", "down"):
            raise ValueError("status must be 'reported' or 'down'")
        self.conn.execute(
            "UPDATE takedown_cases SET status = ?, note = COALESCE(?, note), updated_at = ? WHERE fingerprint_id = ?",
            (status, note, now(), fingerprint_id),
        )
        self.conn.commit()
        self.ledger.append("takedown_status", f"site:{fingerprint_id}", {"status": status})
        return self.get(fingerprint_id)

    def set_pack(self, fingerprint_id: int, path: str, sha256: str) -> None:
        self.conn.execute("UPDATE takedown_cases SET pack_path = ?, pack_sha256 = ?, updated_at = ? WHERE fingerprint_id = ?",
                          (path, sha256, now(), fingerprint_id))
        self.conn.commit()
        self.ledger.append("pack_created", f"site:{fingerprint_id}", {"pdf_sha256": sha256})

    def close(self) -> None:
        self.conn.close()
        self.ledger.close()
