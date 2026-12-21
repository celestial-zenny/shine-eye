"""What people are checking: weekly counts per scam category and verdict, never the messages.

The bot counts, per day, which categories each checked message fell into (from the rule names and
the statement check, not the text). Weekly totals under K_MIN are never published: they go out as
"fewer than 10" (count None). The bot writes the publishable weekly rows to a small JSON file next to
its database; the hunter's sync reads only that file, never the bot's database.
"""

from __future__ import annotations

import json
import os
import tempfile
from datetime import date, timedelta
from pathlib import Path

K_MIN = 10  # smallest count ever published

# Category key -> label. Order is the order on the dashboard.
CATEGORIES = {
    "asks_for_money": "Asks for money",
    "asks_for_personal_data": "Asks for BVN, NIN, PIN or OTP",
    "promises_cash_or_jobs": "Promises cash or jobs",
    "fake_portal_link": "Fake INEC portal link",
    "forward_to_groups": "\"Forward to 10 groups\"",
    "fake_announcement": "Fake INEC announcement",
}
RULE_CATEGORY = {"payment": "asks_for_money", "personal_data": "asks_for_personal_data",
                 "cash_reward": "promises_cash_or_jobs", "fake_portal": "fake_portal_link",
                 "chain_share": "forward_to_groups"}
STATEMENT_REASONS = {"statement_not_found", "statement_changed"}


def categories(verdict) -> list[str]:
    """The categories one checked message falls into, from rule names and verdicts only."""
    found = {RULE_CATEGORY[m.rule] for m in verdict.text.matches if m.rule in RULE_CATEGORY}
    if verdict.verdict == "DANGEROUS" and any(not link.official for link in verdict.links):
        found.add("fake_portal_link")
    if any(key in STATEMENT_REASONS for key, _ in verdict.reasons):
        found.add("fake_announcement")
    return [c for c in CATEGORIES if c in found]


def week_of(day: str) -> str:
    """The Monday (ISO date) of the week holding ``day`` (YYYY-MM-DD)."""
    d = date.fromisoformat(day)
    return (d - timedelta(days=d.weekday())).isoformat()


def weekly(day_rows) -> list[dict]:
    """(day, kind, key, count) rows -> publishable weekly rows; counts under K_MIN become None."""
    totals: dict[tuple[str, str, str], int] = {}
    for day, kind, key, count in day_rows:
        k = (week_of(day), kind, key)
        totals[k] = totals.get(k, 0) + int(count)
    return [{"week": w, "kind": kind, "key": key, "count": n if n >= K_MIN else None}
            for (w, kind, key), n in sorted(totals.items())]


def publishable(rows: list[dict]) -> list[dict]:
    """Check rows read back from the file again: only known kinds, and nothing under K_MIN."""
    out = []
    for r in rows:
        try:
            week = date.fromisoformat(str(r["week"]))
        except (KeyError, ValueError):
            continue
        kind, key, count = r.get("kind"), str(r.get("key", "")), r.get("count")
        if kind not in ("category", "verdict") or (kind == "category" and key not in CATEGORIES):
            continue
        if kind == "verdict" and not key.replace("_", "").isalpha():
            continue
        count = count if isinstance(count, int) and count >= K_MIN else None
        out.append({"week": week.isoformat(), "kind": kind, "key": key, "count": count})
    return out


def write_atomically(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".trends-", suffix=".json")
    with os.fdopen(fd, "w") as f:
        json.dump({"k_min": K_MIN, "rows": rows}, f, indent=1)
    os.replace(tmp, path)


def read(path: Path) -> list[dict]:
    try:
        data = json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return []
    return publishable(data.get("rows", []) if isinstance(data, dict) else [])
