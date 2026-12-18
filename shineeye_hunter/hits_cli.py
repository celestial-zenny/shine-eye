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


REMOTE_HELP = ("work on the live dashboard in Supabase instead of a local database, e.g. from a laptop while the "
               "hunter runs in Azure. Needs SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY in the environment")


def build_parser(prog: str) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog=f"{prog} hits", description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="action", required=True)
    db_help = "SQLite file (default: $SHINEEYE_DB, $SHINEEYE_DATA/shineeye_hits.db or ./shineeye_hits.db)"

    ls = sub.add_parser("list", help="flagged addresses, newest first, with any dismissals")
    ls.add_argument("--all", action="store_true", help="include dismissed addresses")
    ls.add_argument("--json", action="store_true")
    ls.add_argument("--db", default=None, help=db_help)
    ls.add_argument("--remote", action="store_true", help=REMOTE_HELP)

    dismiss = sub.add_parser("dismiss", help="mark addresses as reviewed and not fakes; sync then hides them")
    dismiss.add_argument("domains", nargs="+", metavar="DOMAIN",
                         help="as shown by `hits list`; an accented address can be given in its xn-- form")
    dismiss.add_argument("--reviewer", required=True, help="name of the team member deciding (stays local)")
    dismiss.add_argument("--note", required=True, help="why it is not a fake (stays local)")
    dismiss.add_argument("--db", default=None, help=db_help)
    dismiss.add_argument("--remote", action="store_true", help=REMOTE_HELP)

    restore = sub.add_parser("restore", help="undo a dismissal; the address shows again after the next sync")
    restore.add_argument("domains", nargs="+", metavar="DOMAIN")
    restore.add_argument("--db", default=None, help=db_help)
    restore.add_argument("--remote", action="store_true", help=REMOTE_HELP)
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


# ---- --remote: the live dashboard in Supabase ----------------------------------------------

def _remote_client(console: Console):
    from shineeye_hunter.sync_cli import KEY_ENV, URL_ENV, make_client

    url, key = os.environ.get(URL_ENV, "").strip(), os.environ.get(KEY_ENV, "").strip()
    if not url or not key:
        console.print(f"[bold red]error:[/] --remote needs {URL_ENV} and {KEY_ENV} in the environment "
                      "(the service key is never accepted on the command line)")
        return None
    try:
        return make_client(url, key)
    except ValueError as exc:
        console.print(f"[bold red]error:[/] {exc}")
        return None


def cmd_remote(args, console: Console) -> int:
    from shineeye_hunter.db import Dismissals, HitStore, canonical_domain, punycode
    from shineeye_hunter.sync import SupabaseError, dismiss_remote, fetch_dismissals, restore_remote

    if args.action == "dismiss" and (not args.reviewer.strip() or not args.note.strip()):
        console.print("[bold red]error:[/] --reviewer and --note must not be empty")
        return 2
    client = _remote_client(console)
    if client is None:
        return 2
    try:
        if args.action == "list":
            rows = client.select("domains", "domain,domain_score,reasons,first_seen",
                                 source="eq.certstream", order="first_seen.desc")
            dismissed = fetch_dismissals(client) if args.all else set()
            if args.json:
                print(json.dumps([{"domain": r["domain"], "ascii": punycode(r["domain"]), "score": r["domain_score"],
                                   "reasons": r["reasons"], "first_seen": r["first_seen"]} for r in rows],
                                 indent=2, ensure_ascii=False))
                return 0
            if not rows:
                console.print("no flagged addresses on the dashboard")
            else:
                table = Table(header_style="bold", title="On the dashboard now")
                table.add_column("Address", style="cyan", overflow="fold")
                table.add_column("Score", justify="right")
                table.add_column("First seen (UTC)")
                table.add_column("Why", style="dim", overflow="fold")
                for r in rows:
                    d = r["domain"]
                    shown = d if d.isascii() else f"{d}\n[dim]type: {punycode(d)}[/]"
                    table.add_row(shown, Text(str(r["domain_score"]), style=score_style(r["domain_score"])),
                                  r["first_seen"][:16].replace("T", " "), "; ".join(r["reasons"]))
                console.print(table)
            if args.all and dismissed:
                console.print("dismissed: " + ", ".join(sorted(dismissed)))
            return 0

        domains = [canonical_domain(d) for d in args.domains]
        if args.action == "dismiss":
            dismiss_remote(client, domains)
            # The name and note are kept in a local database on this machine only.
            store = HitStore(args.db or default_db())
            try:
                for d in domains:
                    Dismissals(store.conn).dismiss(d, args.reviewer, args.note)
            finally:
                store.close()
            for d in domains:
                console.print(f"dismissed [cyan]{d}[/]")
            console.print("[dim]Removed from the dashboard now; the hunter's sync leaves it out from now on.[/]")
            return 0

        found = restore_remote(client, domains)
        for d in domains:
            if d in found:
                console.print(f"restored [cyan]{d}[/]; it comes back at the hunter's next sync")
            else:
                console.print(f"[yellow]warning:[/] {d} was not dismissed on the dashboard")
        return 0 if len(found) == len(domains) else 1
    except SupabaseError as exc:
        console.print(f"[bold red]error:[/] {exc}")
        if "dismissals" in str(exc):
            console.print("[dim]If the dismissals table is missing, apply the latest migration in "
                          "dashboard/supabase/migrations.[/]")
        return 1
    except Exception as exc:  # network errors from httpx
        console.print(f"[bold red]error:[/] {type(exc).__name__}: {exc}")
        return 1
    finally:
        client.close()


def main(argv: list[str], prog: str = "shineeye") -> int:
    args = build_parser(prog).parse_args(argv)
    console = Console()
    if args.remote:
        return cmd_remote(args, console)
    return {"list": cmd_list, "dismiss": cmd_dismiss, "restore": cmd_restore}[args.action](args, console)
