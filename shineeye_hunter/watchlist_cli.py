"""`shineeye watchlist report`: the lookalike watchlist, and which of its names the hunter has seen.

Offline: the list is generated, and "seen" means seen in the hunter's own database of CT
certificates. No DNS, no WHOIS, no request to any of the listed names.
"""

from __future__ import annotations

import argparse
import csv
import sqlite3
import sys
from pathlib import Path

from rich.console import Console
from rich.table import Table

from shineeye_hunter import watchlist
from shineeye_hunter.scorer import WATCHLIST, normalize, skeleton


def build_parser(prog: str) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog=f"{prog} watchlist", description="the lookalike watchlist (no DNS, no WHOIS)")
    sub = parser.add_subparsers(dest="action", required=True)
    r = sub.add_parser("report", help="how many lookalikes of each official name, and which the hunter has seen")
    r.add_argument("--db", default="shineeye_hits.db", help="the hunter's database (default: shineeye_hits.db)")
    r.add_argument("--csv", metavar="FILE", help="also write the whole list to FILE")
    return parser


def seen(db: Path) -> list[tuple[str, str, str, str, int]]:
    """(domain, listed name, official, kind, score) for each saved hit on the list. Read-only."""
    if not db.exists():
        return []
    conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        rows = conn.execute("SELECT domain, score FROM hits ORDER BY first_seen").fetchall()
    except sqlite3.OperationalError:
        rows = []
    finally:
        conn.close()
    out = []
    for domain, score in rows:
        hit = watchlist.match(skeleton(normalize(domain)), WATCHLIST)
        if hit:
            out.append((domain, *hit, score))
    return out


def main(argv: list[str] | None = None, prog: str = "shineeye", console: Console | None = None) -> int:
    args = build_parser(prog).parse_args(sys.argv[1:] if argv is None else argv)
    console = console or Console()
    table = Table(title=f"Lookalike watchlist: {len(WATCHLIST)} names")
    table.add_column("Official name")
    table.add_column("Lookalikes", justify="right")
    table.add_column("Kinds")
    for official, kinds in watchlist.summary(WATCHLIST).items():
        table.add_row(official, str(sum(kinds.values())), ", ".join(f"{k} {n}" for k, n in sorted(kinds.items())))
    console.print(table)

    hits = seen(Path(args.db))
    if hits:
        found = Table(title=f"Seen by the hunter ({len(hits)})")
        for col in ("Domain", "Imitates", "How", "Score"):
            found.add_column(col)
        for domain, _name, official, kind, score in hits:
            found.add_row(domain.replace(".", "[.]"), official, watchlist.KIND_WORDS[kind], str(score))
        console.print(found)
    else:
        console.print(f"None of these names is in {args.db} yet.")

    if args.csv:
        with open(args.csv, "w", newline="", encoding="utf-8") as fh:
            writer = csv.writer(fh, lineterminator="\n")
            writer.writerow(["lookalike", "official", "kind"])
            for name, (official, kind) in WATCHLIST.items():
                writer.writerow([name, official, kind])
        console.print(f"wrote {len(WATCHLIST)} names to {args.csv}")
    console.print("Nothing was looked up: no DNS, no WHOIS. A person reviews every hit before anyone acts on it.")
    return 0
