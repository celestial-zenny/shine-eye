"""Watch certificates issued for official INEC names, from the public Certificate Transparency feed only.

A certificate for a name under an official INEC domain is recorded (name, issuer, first and last seen).
Reviewers get an alert when a name appears that is not on the official list (a new subdomain), or when the
issuer of a known name changes. Either can be innocent (a new INEC service, a change of certificate
authority), or a sign that someone got a certificate for an INEC name. Reviewers tell INEC
(iccc@inec.gov.ng); ShineEye never resolves, opens or tests the host.

Each new name and each issuer change is also written to the evidence ledger (``official_cert_seen``).
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone

from shineeye_hunter.official import official_domains

SCHEMA = """
CREATE TABLE IF NOT EXISTS official_certs (
    name       TEXT PRIMARY KEY,
    issuer     TEXT,              -- organisation of the issuing CA, when the feed gives it
    first_seen TEXT NOT NULL,
    last_seen  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS official_cert_alerts (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    name            TEXT NOT NULL,
    kind            TEXT NOT NULL,  -- new_name or issuer_changed
    issuer          TEXT,
    previous_issuer TEXT,
    seen_at         TEXT NOT NULL
);
"""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def official_parent(name: str) -> str | None:
    """The official domain ``name`` falls under (itself or a subdomain), or None."""
    host = name.strip().lower().rstrip(".").removeprefix("*.")
    for d in official_domains():
        if host == d.domain or host.endswith("." + d.domain):
            return d.domain
    return None


def listed(name: str) -> bool:
    host = name.strip().lower().rstrip(".").removeprefix("*.")
    return any(host == d.domain for d in official_domains())


class OfficialCertWatch:
    def __init__(self, conn: sqlite3.Connection, ledger_db=None) -> None:
        self.conn = conn
        self.conn.executescript(SCHEMA)
        self.ledger_db = ledger_db

    def observe(self, name: str, issuer: str | None = None, at: str | None = None) -> dict | None:
        """Record a certificate name; return the alert raised, if any. Non-official names are ignored."""
        if official_parent(name) is None:
            return None
        host = name.strip().lower().rstrip(".")
        at = at or now()
        issuer = (issuer or "").strip()[:200] or None
        row = self.conn.execute("SELECT issuer FROM official_certs WHERE name = ?", (host,)).fetchone()
        alert, entry = None, None
        if row is None:
            self.conn.execute("INSERT INTO official_certs VALUES (?, ?, ?, ?)", (host, issuer, at, at))
            if not listed(host):
                alert = {"name": host, "kind": "new_name", "issuer": issuer, "previous_issuer": None, "seen_at": at}
            entry = {"issuer": issuer, "listed": listed(host), "change": "new_name"}
        else:
            previous = row[0]
            self.conn.execute("UPDATE official_certs SET last_seen = ?, issuer = COALESCE(?, issuer) WHERE name = ?",
                              (at, issuer, host))
            if issuer and previous and issuer != previous:
                alert = {"name": host, "kind": "issuer_changed", "issuer": issuer, "previous_issuer": previous,
                         "seen_at": at}
                entry = {"issuer": issuer, "previous_issuer": previous, "change": "issuer_changed"}
        if alert:
            self.conn.execute("INSERT INTO official_cert_alerts (name, kind, issuer, previous_issuer, seen_at) "
                              "VALUES (:name, :kind, :issuer, :previous_issuer, :seen_at)", alert)
        self.conn.commit()  # before the ledger, which writes to the same file through its own connection
        if entry:
            self._ledger(host, entry)
        return alert

    def _ledger(self, name: str, payload: dict) -> None:
        if self.ledger_db is None:
            return
        from shineeye_hunter.ledger import record

        record(self.ledger_db, "official_cert_seen", name, payload)

    def alerts(self, limit: int = 50) -> list[dict]:
        rows = self.conn.execute("SELECT id, name, kind, issuer, previous_issuer, seen_at FROM official_cert_alerts "
                                 "ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [dict(zip(("id", "name", "kind", "issuer", "previous_issuer", "seen_at"), r)) for r in rows]
