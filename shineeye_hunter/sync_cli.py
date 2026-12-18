"""`shineeye sync`: push flagged domains, scans, campaigns and takedown status to Supabase."""

from __future__ import annotations

import argparse
import json
import os

from rich.console import Console

DEFAULT_DB = "shineeye_hits.db"
URL_ENV = "SUPABASE_URL"
KEY_ENV = "SUPABASE_SERVICE_ROLE_KEY"


def build_parser(prog: str) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=f"{prog} sync",
        description=f"Mirror detection data to the Supabase dashboard. Reads {URL_ENV} and {KEY_ENV} "
                    "from the environment (never from the command line).",
    )
    parser.add_argument("--db", default=DEFAULT_DB, help=f"SQLite file (default: {DEFAULT_DB})")
    parser.add_argument("--screenshots", default="screenshots",
                        help="screenshots saved by `shineeye scan` (default: screenshots/)")
    parser.add_argument("--registry", default=None, help="official links YAML (default: the bot's registry)")
    parser.add_argument("--min-risk", type=int, default=40,
                        help="scanned sites below this risk are left out unless reviewed or in a campaign (default: 40)")
    parser.add_argument("--no-files", action="store_true", help="skip screenshots and evidence pack PDFs")
    parser.add_argument("--dry-run", action="store_true", help="show what would be sent; contact nothing")
    parser.add_argument("--json", action="store_true", help="with --dry-run: print the rows as JSON")
    parser.add_argument("--allow-empty", action="store_true",
                        help="sync even if the database has no flagged domains or sites (clears the dashboard)")
    return parser


def _n(count: int, noun: str) -> str:
    return f"{count} {noun}{'' if count == 1 else 's'}"


def make_client(url: str, key: str):
    from shineeye_hunter.sync import SupabaseClient

    return SupabaseClient(url, key)


def main(argv: list[str], prog: str = "shineeye") -> int:
    args = build_parser(prog).parse_args(argv)
    console = Console()
    try:
        from shineeye_hunter.sync import SupabaseError, apply_dismissals, collect, fetch_dismissals, push_day_stats, run_sync
    except ImportError as exc:
        console.print(f"[bold red]error:[/] sync needs extra packages ({exc.name} is missing): "
                      "pip install -r requirements-sync.txt")
        return 2

    try:
        snap = collect(args.db, screenshots=args.screenshots, registry=args.registry,
                       min_risk=args.min_risk, with_files=not args.no_files)
    except (FileNotFoundError, ValueError) as exc:
        console.print(f"[bold red]error:[/] {exc}")
        return 2
    for warning in snap.warnings:
        console.print(f"[yellow]warning:[/] {warning}")

    def summarize() -> str:
        counts = snap.counts()
        return ", ".join([
            _n(counts["domains"], "flagged domain"), _n(counts["sites"], "scanned site"),
            _n(counts["campaigns"], "campaign"), f"{_n(counts['confirmed'], 'confirmed fake')} ({counts['taken_down']} down)",
            _n(counts["official_links"], "official link"), _n(len(snap.uploads), "file"),
            _n(len(snap.hunter_days), "day") + " of hunter totals",
        ] + ([f"{snap.dismissed} dismissed left out"] if snap.dismissed else []))

    counts, summary = snap.counts(), summarize()

    if args.dry_run:
        if args.json:
            data = {**snap.tables(), "hunter_daily": snap.hunter_days, "files": [{"path": u.path, "content_type": u.content_type,
                                                "bytes": len(u.data)} for u in snap.uploads]}
            print(json.dumps(data, indent=2))
        else:
            console.print(f"dry run, nothing sent: {summary}")
        return 0

    # Dismissing every flagged address is a reason to empty the list, not a sign of the wrong --db.
    stats_only = not counts["domains"] and not counts["sites"] and not args.allow_empty and not snap.dismissed
    if stats_only and not snap.hunter_days:
        console.print(f"[bold red]error:[/] {args.db} has no flagged domains or scanned sites. Syncing it would "
                      "empty the dashboard; check --db, or pass --allow-empty if that is what you want")
        return 2

    url, key = os.environ.get(URL_ENV, "").strip(), os.environ.get(KEY_ENV, "").strip()
    if not url or not key:
        console.print(f"[bold red]error:[/] set {URL_ENV} and {KEY_ENV} in the environment "
                      "(the service key is never accepted on the command line)")
        return 2

    try:
        client = make_client(url, key)
    except ValueError as exc:
        console.print(f"[bold red]error:[/] {exc}")
        return 2
    if any(d["source"] == "certstream" for d in snap.domains):
        # Addresses a reviewer dismissed from another machine (`shineeye hits dismiss --remote`).
        try:
            apply_dismissals(snap, fetch_dismissals(client))
        except Exception as exc:  # a missing table must not stop the sync
            console.print(f"[yellow]warning:[/] could not read dismissals made elsewhere ({exc}). If the "
                          "dismissals table is missing, apply the latest migration in dashboard/supabase/migrations")
        counts, summary = snap.counts(), summarize()
        stats_only = not counts["domains"] and not counts["sites"] and not args.allow_empty and not snap.dismissed

    try:
        if not stats_only:
            try:
                with console.status("syncing...") as status:
                    report = run_sync(snap, client, on_progress=lambda message: status.update(message))
            except SupabaseError as exc:
                console.print(f"[bold red]error:[/] {exc}")
                console.print("[dim]Nothing was deleted; rows written before the error stay until the next sync.[/]")
                return 1
            except Exception as exc:  # network errors from httpx
                console.print(f"[bold red]error:[/] {type(exc).__name__}: {exc}")
                return 1
            console.print(f"synced: {summary} ({report['files_uploaded']} new uploaded)")
        try:
            sent = push_day_stats(snap, client)
        except Exception as exc:  # the stats strip is extra: never fail the sync over it
            console.print(f"[yellow]warning:[/] hunter totals not sent ({exc}). If the hunter_daily table is "
                          "missing, apply the latest migration in dashboard/supabase/migrations")
            return 1 if stats_only else 0
    finally:
        client.close()
    if stats_only:
        console.print(f"nothing flagged yet, so the dashboard's flagged data was left as is; "
                      f"sent {_n(sent, 'day')} of hunter totals")
    return 0
