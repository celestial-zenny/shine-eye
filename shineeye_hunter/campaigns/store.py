"""SQLite storage for kit fingerprints (same database file as domain hits)."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from shineeye_hunter.campaigns.fingerprint import Fingerprint
from shineeye_hunter.campaigns.infra import Infra

SCHEMA = """
CREATE TABLE IF NOT EXISTS fingerprints (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    url           TEXT NOT NULL,
    final_url     TEXT NOT NULL UNIQUE,
    host          TEXT NOT NULL,
    title         TEXT NOT NULL,
    html_tags     TEXT NOT NULL,  -- space-separated start tags
    html_hash     TEXT NOT NULL,
    script_hashes TEXT NOT NULL,  -- JSON arrays
    style_hashes  TEXT NOT NULL,
    favicon_hash  INTEGER,
    form_fields   TEXT NOT NULL,
    form_actions  TEXT NOT NULL,
    official      INTEGER NOT NULL DEFAULT 0,
    risk_score    INTEGER,
    scanned_at    TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS infrastructure (
    fingerprint_id INTEGER PRIMARY KEY REFERENCES fingerprints(id),
    data           TEXT NOT NULL,  -- JSON Infra: registrar, dates, name servers, IPs, networks
    looked_up_at   TEXT NOT NULL
);
"""

_JSON_FIELDS = ("script_hashes", "style_hashes", "form_fields", "form_actions")


class FingerprintStore:
    def __init__(self, path: str | Path = "shineeye_hits.db") -> None:
        self.conn = sqlite3.connect(str(path))
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    def save(self, fp: Fingerprint) -> int:
        """Insert or refresh (by final URL) a fingerprint; returns its id."""
        row = {
            "url": fp.url,
            "final_url": fp.final_url,
            "host": fp.host,
            "title": fp.title,
            "html_tags": " ".join(fp.html_tags),
            "html_hash": fp.html_hash,
            "favicon_hash": fp.favicon_hash,
            "official": int(fp.official),
            "risk_score": fp.risk_score,
            "scanned_at": fp.scanned_at,
            **{name: json.dumps(getattr(fp, name)) for name in _JSON_FIELDS},
        }
        cols = ", ".join(row)
        marks = ", ".join(f":{c}" for c in row)
        updates = ", ".join(f"{c} = excluded.{c}" for c in row if c != "final_url")
        fp.id = self.conn.execute(
            f"INSERT INTO fingerprints ({cols}) VALUES ({marks}) "
            f"ON CONFLICT(final_url) DO UPDATE SET {updates} RETURNING id",
            row,
        ).fetchone()[0]
        self.conn.commit()
        return fp.id

    def all(self) -> list[Fingerprint]:
        rows = self.conn.execute("SELECT * FROM fingerprints ORDER BY id").fetchall()
        infra = {r[0]: Infra.from_json(r[1]) for r in
                 self.conn.execute("SELECT fingerprint_id, data FROM infrastructure")}
        fps = [_from_row(r) for r in rows]
        for fp in fps:
            fp.infra = infra.get(fp.id)
        return fps

    def save_infra(self, fingerprint_id: int, infra: Infra) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO infrastructure (fingerprint_id, data, looked_up_at) VALUES (?, ?, ?)",
            (fingerprint_id, infra.to_json(), infra.looked_up_at),
        )
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()


def _from_row(row: sqlite3.Row) -> Fingerprint:
    return Fingerprint(
        id=row["id"],
        url=row["url"],
        final_url=row["final_url"],
        host=row["host"],
        title=row["title"],
        html_tags=row["html_tags"].split(),
        html_hash=row["html_hash"],
        favicon_hash=row["favicon_hash"],
        official=bool(row["official"]),
        risk_score=row["risk_score"],
        scanned_at=row["scanned_at"],
        **{name: json.loads(row[name]) for name in _JSON_FIELDS},
    )
