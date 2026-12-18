"""`shineeye hits`: review the addresses the hunter flagged, and dismiss the ones that are not fakes.

A dismissed address stays in the local database, so it can be restored, but `shineeye sync`
leaves it off the public dashboard. The reviewer's name and note never leave this machine.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from rich.console import Console
from rich.table import Table
from rich.text import Text

from shineeye_hunter.cli import score_style


def default_db() -> str:
    """$SHINEEYE_DB, else shineeye_hits.db in $SHINEEYE_DATA (set in the Docker image), else here."""
    if os.environ.get("SHINEEYE_DB"):
        return os.environ["SHINEEYE_DB"]
    if os.environ.get("SHINEEYE_DATA"):
        return str(Path(os.environ["SHINEEYE_DATA"]) / "shineeye_hits.db")
    return "shineeye_hits.db"


def build_parser(prog: str) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog=f"{prog} hits", description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="action", required=True)
    db_help = "SQLite file (default: $SHINEEYE_DB, $SHINEEYE_DATA/shineeye_hits.db or ./shineeye_hits.db)"

    ls = sub.add_parser("list", help="flagged addresses, newest first, with any dismissals")
    ls.add_argument("--all", action="store_true", help="include dismissed addresses")
    ls.add_argument("--json", action="store_true")
    ls.add_argument("--db", default=None, help=db_help)

    dismiss = sub.add_parser("dismiss", help="mark addresses as reviewed and not fakes; sync then hides them")
    dismiss.add_argument("domains", nargs="+", metavar="DOMAIN",
                         help="as shown by `hits list`; an accented address can be given in its xn-- form")
    dismiss.add_argument("--reviewer", required=True, help="name of the team member deciding (stays local)")
    dismiss.add_argument("--note", required=True, help="why it is not a fake (stays local)")
    dismiss.add_argument("--db", default=None, help=db_help)

    restore = sub.add_parser("restore", help="undo a dismissal; the address shows again after the next sync")
    restore.add_argument("domains", nargs="+", metavar="DOMAIN")
    restore.add_argument("--db", default=None, help=db_help)
    return parser


def _open(path: str | None, console: Console):
    from shineeye_hunter.db import Dismissals, HitStore

    path = path or default_db()
    if not Path(path).is_file():
        console.print(f"[bold red]error:[/] no database at {path}; pass --db")
        return None, None
    store = HitStore(path)
    return store, Dismissals(store.conn)


def cmd_list(args, console: Console) -> int:
    from shineeye_hunter.db import punycode

    store, dismissals = _open(args.db, console)
    if store is None:
        return 2
    try:
        hits, dismissed = store.all(), dismissals.all()
    finally:
        store.close()
    rows = [(d, s, r, f, dismissed.get(d)) for d, s, r, f in reversed(hits) if args.all or d not in dismissed]

    if args.json:
        print(json.dumps([{"domain": d, "ascii": punycode(d), "score": s, "reasons": r, "first_seen": f,
                           "dismissed": x is not None} for d, s, r, f, x in rows], indent=2, ensure_ascii=False))
        return 0
    if not rows:
        console.print("no flagged addresses" + ("" if args.all else " waiting for review"))
        return 0
    table = Table(header_style="bold")
    table.add_column("Address", style="cyan", overflow="fold")
    table.add_column("Score", justify="right")
    table.add_column("First seen (UTC)")
    table.add_column("Why", style="dim", overflow="fold")
    if args.all:
        table.add_column("Dismissed")
    for d, s, r, f, x in rows:
        shown = d if d.isascii() else f"{d}\n[dim]type: {punycode(d)}[/]"
        cells = [shown, Text(str(s), style=score_style(s)), f[:16].replace("T", " "), "; ".join(r)]
        if args.all:
            cells.append(f"{x['dismissed_at'][:10]} by {x['reviewer']}" if x else "")
        table.add_row(*cells)
    console.print(table)
    hidden = len(dismissed)
    if hidden and not args.all:
        console.print(f"[dim]{hidden} dismissed address{'es' if hidden != 1 else ''} not shown (--all to see)[/]")
    return 0


def cmd_dismiss(args, console: Console) -> int:
    if not args.reviewer.strip() or not args.note.strip():
        console.print("[bold red]error:[/] --reviewer and --note must not be empty")
        return 2
    store, dismissals = _open(args.db, console)
    if store is None:
        return 2
    try:
        flagged = {d for d, *_ in store.all()}
        for domain in args.domains:
            saved = dismissals.dismiss(domain, args.reviewer, args.note)
            if saved in flagged:
                console.print(f"dismissed [cyan]{saved}[/]")
            else:
                console.print(f"[yellow]warning:[/] {saved} has not been flagged; it will stay hidden if it is later")
    finally:
        store.close()
    console.print("[dim]The dashboard drops it at the next sync.[/]")
    return 0


def cmd_restore(args, console: Console) -> int:
    from shineeye_hunter.db import canonical_domain

    store, dismissals = _open(args.db, console)
    if store is None:
        return 2
    status = 0
    try:
        for domain in args.domains:
            if dismissals.restore(domain):
                console.print(f"restored [cyan]{canonical_domain(domain)}[/]")
            else:
                console.print(f"[yellow]warning:[/] {canonical_domain(domain)} was not dismissed")
                status = 1
    finally:
        store.close()
    return status


def main(argv: list[str], prog: str = "shineeye") -> int:
    args = build_parser(prog).parse_args(argv)
    console = Console()
    return {"list": cmd_list, "dismiss": cmd_dismiss, "restore": cmd_restore}[args.action](args, console)
