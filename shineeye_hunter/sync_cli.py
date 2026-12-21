"""`shineeye sync`: push flagged domains, scans, campaigns and takedown status to Supabase."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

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
    parser.add_argument("--trends", default=None,
                        help="the bot's weekly counts file (default: trends.json next to $SHINEEYE_BOT_DB, if it exists)")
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


def apply_review_actions(db, client, console) -> int:
    """Apply confirm/reject actions queued on the /review page. Returns how many changed a case."""
    from shineeye_hunter.campaigns import FingerprintStore
    from shineeye_hunter.scorer import is_whitelisted
    from shineeye_hunter.sync.supabase import fetch_review_actions, mark_review_action
    from shineeye_hunter.takedown.cases import CaseStore

    try:
        actions = fetch_review_actions(client)
    except Exception as exc:  # a missing table must not stop the sync
        console.print(f"[yellow]warning:[/] could not read review actions ({exc}). If the review_actions table "
                      "is missing, apply the latest migration in dashboard/supabase/migrations")
        return 0
    if not actions:
        return 0
    store, cases = FingerprintStore(db), CaseStore(db)
    applied = 0
    try:
        sites = {f.id: f for f in store.all()}
        for action in actions:
            fp, confirm = sites.get(action["site_id"]), action["action"] == "confirm"
            if fp is None:
                result = "unknown site"
            elif confirm and (fp.official or is_whitelisted(fp.host)):
                result = "official INEC domain: never confirmed"
            else:
                case = cases.get(fp.id)
                try:
                    case = cases.review(fp.id, confirm, action["reviewer"], case.note if case else "")
                    result, applied = "applied", applied + 1
                    console.print(f"review page: {action['reviewer']} {action['action']}ed site #{fp.id} "
                                  f"({case.progress})")
                except ValueError as exc:
                    result = str(exc)
            mark_review_action(client, action["id"], result)
    finally:
        store.close()
        cases.close()
    return applied


def update_ledger(db, snap, remote_dismissed, client, console) -> str:
    """Ledger what sync learned, sign a checkpoint every 6 hours, publish the checkpoints. Never fails the sync."""
    import base64

    from shineeye_hunter.db import read_dismissed
    from shineeye_hunter.ledger import Ledger, public_raw, signing_key_from_env
    from shineeye_hunter.ledger.hooks import reconcile_dismissals, record_registry
    from shineeye_hunter.sync.supabase import push_checkpoints

    try:
        ledger = Ledger.open(db)
    except Exception as exc:
        return f"[yellow]warning:[/] ledger not updated ({type(exc).__name__})"
    try:
        notes = []
        if remote_dismissed is not None:  # only when the remote list was read: a failed read is not a restore
            added = reconcile_dismissals(ledger, set(remote_dismissed) | read_dismissed(ledger.conn))
            if added:
                notes.append(f"{added} dismissal change(s)")
        if record_registry(ledger, snap.official_links):
            notes.append("official list changed")
        try:
            key = signing_key_from_env()
        except ValueError as exc:
            key = None
            console.print(f"[yellow]warning:[/] {exc}")
        public = {}
        if key is not None:
            cp = ledger.checkpoint_if_due(key)
            if cp:
                notes.append(f"signed checkpoint at entry {cp.seq}")
            raw = public_raw(key)
            from shineeye_hunter.ledger import key_id_of
            public[key_id_of(raw)] = base64.b64encode(raw).decode()
        try:
            sent = push_checkpoints(client, ledger.checkpoints(), public)
            if sent:
                notes.append(f"{sent} checkpoint(s) published")
        except Exception as exc:
            console.print(f"[yellow]warning:[/] ledger checkpoints not published ({exc}). If the "
                          "ledger_checkpoints table is missing, apply the latest migration in dashboard/supabase/migrations")
        return ("ledger: " + ", ".join(notes)) if notes else ""
    except Exception as exc:
        return f"[yellow]warning:[/] ledger not updated ({type(exc).__name__}: {exc})"
    finally:
        ledger.close()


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
    try:
        if apply_review_actions(args.db, client, console):  # statuses changed: read the database again
            snap = collect(args.db, screenshots=args.screenshots, registry=args.registry,
                           min_risk=args.min_risk, with_files=not args.no_files)
            counts, summary = snap.counts(), summarize()
            stats_only = not counts["domains"] and not counts["sites"] and not args.allow_empty and not snap.dismissed
    except Exception as exc:
        console.print(f"[yellow]warning:[/] review actions not applied ({type(exc).__name__}: {exc})")
    remote_dismissed = None
    if any(d["source"] == "certstream" for d in snap.domains):
        # Addresses a reviewer dismissed from another machine (`shineeye hits dismiss --remote`).
        try:
            remote_dismissed = fetch_dismissals(client)
            apply_dismissals(snap, remote_dismissed)
        except Exception as exc:  # a missing table must not stop the sync
            console.print(f"[yellow]warning:[/] could not read dismissals made elsewhere ({exc}). If the "
                          "dismissals table is missing, apply the latest migration in dashboard/supabase/migrations")
        counts, summary = snap.counts(), summarize()
        stats_only = not counts["domains"] and not counts["sites"] and not args.allow_empty and not snap.dismissed

    trends_file = args.trends or (str(Path(os.environ["SHINEEYE_BOT_DB"]).with_name("trends.json"))
                                  if os.environ.get("SHINEEYE_BOT_DB") else None)
    if trends_file and Path(trends_file).is_file():
        # Only this small file of counts (10 or more, else "fewer than 10"); never the bot's database.
        from shineeye_hunter.bot.trends import read as read_trends
        from shineeye_hunter.sync.supabase import push_trends

        try:
            sent = push_trends(client, read_trends(Path(trends_file)))
            if sent:
                console.print(f"trends: {sent} weekly count(s) published")
        except Exception as exc:
            console.print(f"[yellow]warning:[/] trends not published ({exc}). If the check_trends table is "
                          "missing, apply the latest migration in dashboard/supabase/migrations")

    trainer_file = (str(Path(trends_file).with_name("trainer.json")) if trends_file else None)
    if trainer_file and Path(trainer_file).is_file():
        # Per-lesson quiz results, 10 or more answers only; never the bot's database.
        from shineeye_hunter.bot.quiz import read as read_trainer
        from shineeye_hunter.sync.supabase import push_trainer

        try:
            sent = push_trainer(client, read_trainer(Path(trainer_file)))
            if sent:
                console.print(f"trainer: {sent} lesson result(s) published")
        except Exception as exc:
            console.print(f"[yellow]warning:[/] trainer results not published ({exc}). If the trainer_results "
                          "table is missing, apply the latest migration in dashboard/supabase/migrations")

    # Certificates for official INEC names (from the CT feed only): alerts for reviewers, never public.
    try:
        import sqlite3 as _sqlite3

        from shineeye_hunter.official_watch import OfficialCertWatch
        from shineeye_hunter.sync.supabase import push_official_cert_alerts

        with _sqlite3.connect(args.db) as conn:
            alerts = OfficialCertWatch(conn).alerts(200)
        if alerts and push_official_cert_alerts(client, alerts):
            console.print(f"official-domain alerts: {len(alerts)} sent to the review page")
    except Exception as exc:
        console.print(f"[yellow]warning:[/] official-domain alerts not sent ({exc}). If the official_cert_alerts "
                      "table is missing, apply the latest migration in dashboard/supabase/migrations")

    ledger_note = update_ledger(args.db, snap, remote_dismissed, client, console)
    if ledger_note:
        console.print(ledger_note)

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
