"""`shineeye backfill`: score real domains from the public Certificate Transparency logs."""

from __future__ import annotations

import argparse

from rich.console import Console

from shineeye_hunter.backfill import DEFAULT_TERMS, collect, score_and_save
from shineeye_hunter.db import HitStore
from shineeye_hunter.scorer import FLAG_THRESHOLD


def build_parser(prog: str = "shineeye backfill") -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog=prog,
        description="Ask crt.sh for certificates whose names contain INEC-related words, score each "
        "name and save hits with the date the certificate was logged. Only crt.sh is contacted; "
        "the domains themselves are never visited.",
    )
    p.add_argument("--days", type=int, default=365, help="only certificates logged in the last N days (default 365)")
    p.add_argument("--term", action="append", dest="terms", metavar="WORD",
                   help=f"search word, repeatable (default: {len(DEFAULT_TERMS)} narrow INEC lookalike words)")
    p.add_argument("--db", default="shineeye_hits.db", help="SQLite file for hits (default: shineeye_hits.db)")
    p.add_argument("--min-score", type=int, default=FLAG_THRESHOLD, help=f"minimum score to save (default {FLAG_THRESHOLD})")
    p.add_argument("--dry-run", action="store_true", help="score and print, save nothing")
    return p


def main(argv: list[str] | None = None, get=None) -> int:
    args = build_parser().parse_args(argv)
    console = Console()
    terms = tuple(args.terms or DEFAULT_TERMS)
    failed: list[str] = []

    def on_error(term: str, exc: Exception) -> None:
        failed.append(term)
        console.print(f"[yellow]crt.sh query for '{term}' failed: {exc}[/]")

    console.print(f"[dim]asking crt.sh {len(terms)} searches (last {args.days} days); this takes a few minutes[/]")
    kwargs = {"get": get, "pause": 0} if get else {}
    def on_result(term: str, count: int) -> None:
        console.print(f"[dim]  {term}: {count} certificate names[/]")

    names = collect(terms, days=args.days, on_error=on_error, on_result=on_result, **kwargs)
    store = None if args.dry_run else HitStore(args.db)
    try:
        hits = score_and_save(names, store, args.min_score)
    finally:
        if store:
            store.close()
    for result, logged_at, new in hits:
        mark = "[bold red]NEW[/]" if new else "   "
        console.print(f"{mark} {result.score:3d}  {result.domain}  [dim]{logged_at:%Y-%m-%d}  {'; '.join(result.reasons)}[/]")
    saved = sum(1 for *_, new in hits if new)
    where = "nothing saved (dry run)" if args.dry_run else f"{saved} new saved to {args.db}"
    console.print(f"{len(names):,} certificate names scored, {len(hits)} at {args.min_score}+, {where}")
    if failed:
        console.print(f"[yellow]{len(failed)} of {len(terms)} queries failed; run again later to fill the gaps[/]")
    return 1 if failed and len(failed) == len(terms) else 0
