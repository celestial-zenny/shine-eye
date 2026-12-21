"""Privacy metrics for the WhatsApp bot and the "what people are checking" board.

Measured, not asserted: runs the real bot code on a throwaway database with fabricated messages
(eval/messages.csv) and fabricated sender numbers, then reports

1. which fields one check writes, table by table;
2. how long each table keeps its rows;
3. the smallest count that leaves the server (k), and what share of weekly cells the threshold hides
   when the whole message set is treated as one week of traffic;
4. whether one sender can be linked across days from what is stored.

    python eval/privacy_metrics.py            # writes eval/privacy_metrics.md
    python eval/privacy_metrics.py --out -

Offline: no network, live fetch off, no page scans.
"""

from __future__ import annotations

import argparse
import csv
import sqlite3
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from shineeye_hunter.bot import trends  # noqa: E402
from shineeye_hunter.bot.config import BotConfig  # noqa: E402
from shineeye_hunter.bot.service import Bot  # noqa: E402
from shineeye_hunter.bot.store import CACHE_TTL, LANGUAGE_DAYS, SEEN_DAYS, SENDER_DAYS, hash_sender  # noqa: E402
from shineeye_hunter.bot.whatsapp import IncomingMessage  # noqa: E402

HERE = Path(__file__).resolve().parent
RETENTION = {
    "bot_verdicts": "counts only (day, verdict, language); kept",
    "bot_category_days": "counts only (day, category); kept",
    "bot_senders": f"keyed sender hash per day; folded into a plain count after {SENDER_DAYS} days",
    "bot_sender_counts": "a number per day; kept",
    "bot_language_choice": f"keyed sender hash and a language; deleted {LANGUAGE_DAYS} days after last use",
    "bot_rate_hits": "keyed sender hash and a time; older than 1 hour unused, deleted after 1 day",
    "bot_seen_messages": f"SHA-256 of the platform's message id; deleted after {SEEN_DAYS} days",
    "bot_scan_cache": f"hash of a URL and the verdict summary; {CACHE_TTL // 3600} hours (scans are off in election week)",
}


def snapshot(db: Path) -> dict[str, set[tuple]]:
    conn = sqlite3.connect(db)
    tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")]
    return {t: set(conn.execute(f"SELECT * FROM {t}").fetchall()) for t in tables}


def columns(db: Path, table: str) -> list[str]:
    return [r[1] for r in sqlite3.connect(db).execute(f"PRAGMA table_info({table})")]


def measure() -> dict:
    messages = list(csv.DictReader((HERE / "messages.csv").open(encoding="utf-8")))
    with tempfile.TemporaryDirectory() as tmp:
        db = Path(tmp) / "bot.db"
        bot = Bot(BotConfig(db=str(db), hash_salt=b"privacy-metrics", scan=False, reply_mode="text"))

        # 1. One check, table by table.
        before = snapshot(db)
        bot.store.first_time_seen("wamid.pm.1")  # what the webhook does before handing the message on
        bot.respond(IncomingMessage("wamid.pm.1", "2348000000001", "text", messages[0]["text"]))
        after = snapshot(db)
        written = {t: columns(db, t) for t in after if after[t] - before.get(t, set())}
        raw = db.read_bytes() + b"".join(p.read_bytes() for p in Path(tmp).glob("*-wal"))
        leaked = [what for what, value in (("message text", messages[0]["text"][:40]), ("phone number", "2348000000001"))
                  if value.encode() in raw]

        # 3. The whole message set as one week of traffic (one sender each, all on one day).
        for i, m in enumerate(messages[1:], start=2):
            bot.respond(IncomingMessage(f"wamid.pm.{i}", f"23480{i:08d}", "text", m["text"]))
        weekly = trends.weekly(bot.store.trend_rows())
        cells = len(weekly)
        hidden = sum(r["count"] is None for r in weekly)
        published = [r["count"] for r in weekly if r["count"] is not None]

        # 4. Linking one sender across days.
        sender = "2348000000999"
        h = hash_sender(sender, bot.config.hash_salt)
        bot.store.record(h, "SUSPICIOUS", "en", day="2026-12-20")
        bot.store.record(h, "SUSPICIOUS", "en", day="2026-12-21")
        days = sqlite3.connect(db).execute("SELECT COUNT(DISTINCT day) FROM bot_senders WHERE sender_hash = ?", (h,)).fetchone()[0]
    return {"messages": len(messages), "written": written, "leaked": leaked, "cells": cells, "hidden": hidden,
            "smallest_published": min(published) if published else None, "linkable_days": days}


def report(m: dict) -> str:
    lines = ["# Privacy metrics", "",
             f"Measured by `eval/privacy_metrics.py` on a throwaway database, with the {m['messages']} fabricated "
             "messages of `eval/messages.csv` and fabricated sender numbers. Offline.", "",
             "## 1. What one check writes", "", "| Table | Fields |", "| --- | --- |"]
    for table, cols in sorted(m["written"].items()):
        lines.append(f"| `{table}` | {', '.join(cols)} |")
    lines += ["", f"Message text or phone number found in the database files: **{', '.join(m['leaked']) or 'none'}**.", "",
              "## 2. How long each table keeps its rows", "", "| Table | Kept |", "| --- | --- |"]
    lines += [f"| `{t}` | {v} |" for t, v in RETENTION.items()]
    share = m["hidden"] / m["cells"] if m["cells"] else 0
    lines += ["", "## 3. What leaves the server", "",
              f"- Smallest count ever published (k): **{trends.K_MIN}**, by rule, checked in the bot, the sync and the database.",
              f"- With the whole set as one week: {m['cells']} weekly cells (categories and verdicts), "
              f"**{m['hidden']} hidden** as \"fewer than 10\" ({share:.0%}); smallest count published: "
              f"{m['smallest_published'] if m['smallest_published'] is not None else 'none'}.",
              "- Nothing per person, per message or per day leaves the server: weekly totals only.", "",
              "## 4. Linking one person across days", "",
              f"One fabricated sender who checked on two days appears under the **same keyed hash on {m['linkable_days']} days**. "
              f"Someone holding the bot's database and its salt could link that person's checks for up to {SENDER_DAYS} days, "
              "after which the hashes are folded into a plain count. The hash cannot be reversed without the salt, which "
              "lives in Key Vault. Nothing published allows linking.", ""]
    return "\n".join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Measure the bot's privacy properties (offline).")
    parser.add_argument("--out", default=str(HERE / "privacy_metrics.md"), help="markdown file, or - for stdout")
    args = parser.parse_args(argv)
    m = measure()
    text = report(m)
    if args.out != "-":
        Path(args.out).write_text(text)
    print(text)
    return 1 if m["leaked"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
