"""`shineeye statements`: the INEC press releases the bot compares forwarded announcements with.

  shineeye statements list             releases the bot has, newest first
  shineeye statements fetch            re-read inecnigeria.org/press and save the releases
  shineeye statements check "MESSAGE"  what the bot would say about MESSAGE as an INEC announcement

Only inecnigeria.org/press and the release pages it links to are read, two seconds apart.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from rich.console import Console
from rich.table import Table

from shineeye_hunter.bot.statements import BUNDLED, MIN_TEXT_WORDS, StatementLibrary, content_words, describe, refresh


def default_file() -> str:
    """Where the bot keeps refreshed releases: $SHINEEYE_STATEMENTS_FILE, else next to the bot database."""
    if os.environ.get("SHINEEYE_STATEMENTS_FILE"):
        return os.environ["SHINEEYE_STATEMENTS_FILE"]
    return str(Path(os.environ.get("SHINEEYE_BOT_DB", "shineeye_bot.db")).parent / "inec_statements.json")


def build_parser(prog: str) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog=f"{prog} statements", description=__doc__.split("\n\n")[0])
    parser.add_argument("--file", default=None,
                        help="releases file (default: $SHINEEYE_STATEMENTS_FILE or inec_statements.json next to the "
                             "bot database); the copy bundled with ShineEye is used under it")
    sub = parser.add_subparsers(dest="action", required=True)
    ls = sub.add_parser("list", help="releases the bot has, newest first")
    ls.add_argument("--json", action="store_true")
    fetch = sub.add_parser("fetch", help="re-read inecnigeria.org/press and save the releases to --file")
    fetch.add_argument("--max-pages", type=int, default=40, help="release pages to read at most (default: 40)")
    fetch.add_argument("--all", action="store_true", help="re-read every release, not only new ones")
    check = sub.add_parser("check", help="compare MESSAGE with the releases")
    check.add_argument("message")
    check.add_argument("--json", action="store_true")
    return parser


def main(argv: list[str], prog: str = "shineeye") -> int:
    args = build_parser(prog).parse_args(argv)
    console = Console()
    path = args.file or default_file()
    library = StatementLibrary.load(BUNDLED, path)

    if args.action == "fetch":
        known = StatementLibrary() if args.all else library
        try:
            count = refresh(known, path, max_pages=args.max_pages)
        except Exception as exc:
            console.print(f"[red]Could not read inecnigeria.org/press:[/red] {type(exc).__name__}: {exc}")
            return 1
        console.print(f"Saved {count} press releases to {path}")
        return 0

    if args.action == "list":
        if args.json:
            print(json.dumps([vars(s) for s in library.statements], ensure_ascii=False, indent=1))
            return 0
        table = Table(title=f"INEC press releases ({len(library.statements)}, fetched {library.fetched_at or 'never'})")
        table.add_column("Date")
        table.add_column("Title")
        table.add_column("Text", justify="right")
        for s in library.statements:
            table.add_row(s.date or "–", s.title, f"{len(s.text):,} chars" if len(content_words(s.text)) >= MIN_TEXT_WORDS
                      else "picture or PDF only")
        console.print(table)
        return 0

    result = library.check(args.message)
    if args.json:
        print(json.dumps(result.as_dict() if result else None, ensure_ascii=False, indent=1))
        return 0
    if result is None:
        console.print("Not checked: the message does not read like an INEC announcement, or is too short.")
        return 0
    console.print(f"[bold]{result.status}[/bold] (topic {result.topic:.2f}, formal: {result.formal})")
    if result.statement:
        console.print(f"Closest release: {describe(result.statement)}\n{result.statement.url}")
    if result.changed:
        console.print(f"Not in the release: {', '.join(result.changed)}")
    return 0
