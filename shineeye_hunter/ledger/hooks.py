"""Ledger writes made by the existing stores and by `shineeye sync`."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from shineeye_hunter.ledger import Ledger, canonical, sha256


def db_path(conn: sqlite3.Connection) -> Path | None:
    """The file behind a SQLite connection (None for an in-memory database)."""
    for _, name, file in conn.execute("PRAGMA database_list"):
        if name == "main" and file:
            return Path(file)
    return None


def state(ledger: Ledger, kinds: tuple[str, ...]) -> dict[str, str]:
    """subject -> the latest of ``kinds`` recorded for it."""
    marks = ",".join("?" * len(kinds))
    rows = ledger.conn.execute(f"SELECT subject, kind FROM ledger WHERE kind IN ({marks}) ORDER BY seq", kinds)
    latest: dict[str, str] = {}
    for subject, kind in rows:
        latest[subject] = kind
    return latest


def reconcile_dismissals(ledger: Ledger, dismissed: set[str]) -> int:
    """Ledger dismissals made elsewhere (``--remote``, the review page) and their undoing. Returns entries added."""
    latest, added = state(ledger, ("dismiss", "restore")), 0
    for domain in sorted(dismissed):
        if latest.get(domain) != "dismiss":
            ledger.append("dismiss", domain, {"via": "remote"})
            added += 1
    for domain, kind in sorted(latest.items()):
        if kind == "dismiss" and domain not in dismissed:
            ledger.append("restore", domain, {"via": "remote"})
            added += 1
    return added


def record_registry(ledger: Ledger, official_rows: list[dict]) -> bool:
    """A ``registry_change`` entry when the official list differs from the last one ledgered."""
    digest = sha256(canonical(sorted(official_rows, key=lambda r: r["domain"])))
    row = ledger.conn.execute(
        "SELECT payload FROM ledger WHERE kind = 'registry_change' ORDER BY seq DESC LIMIT 1").fetchone()
    if row and digest in row[0]:
        return False
    ledger.append("registry_change", "official_domains", {"sha256": digest, "domains": len(official_rows)})
    return True
