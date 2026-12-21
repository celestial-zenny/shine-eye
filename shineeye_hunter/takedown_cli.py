"""`shineeye takedown`: review flagged sites, build evidence packs, track status."""

from __future__ import annotations

import argparse
import json

from rich.console import Console
from rich.table import Table
from rich.text import Text

from shineeye_hunter.livefetch import add_live_flag, warn_unless_live
from shineeye_hunter.cli import score_style

DEFAULT_DB = "shineeye_hits.db"


def build_parser(prog: str) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog=f"{prog} takedown")
    sub = parser.add_subparsers(dest="action", required=True)

    ls = sub.add_parser("list", help="scanned suspect sites and their review/takedown status")
    ls.add_argument("--db", default=DEFAULT_DB)
    ls.add_argument("--min-risk", type=int, default=40, help="hide sites below this risk (default: 40)")
    ls.add_argument("--json", action="store_true")

    review = sub.add_parser("review", help="record a team member's decision on a flagged site")
    review.add_argument("id", type=int, help="site id from `takedown list`")
    decision = review.add_mutually_exclusive_group(required=True)
    decision.add_argument("--confirm", action="store_true", help="it is a fake: allow a takedown pack")
    decision.add_argument("--reject", action="store_true", help="it is not a fake")
    review.add_argument("--reviewer", required=True, help="your pseudonym (R1, R2) or name (turned into a pseudonym, kept local); confirming needs two different reviewers")
    review.add_argument("--note", default="", help="why (kept in the pack)")
    review.add_argument("--db", default=DEFAULT_DB)

    pack = sub.add_parser("pack", help="build the evidence pack (PDF, JSON, screenshot) for confirmed sites")
    pack.add_argument("ids", type=int, nargs="*", help="site ids (default with --all-confirmed: every confirmed site)")
    pack.add_argument("--all-confirmed", action="store_true", help="every confirmed site that has no pack yet")
    pack.add_argument("--draft", action="store_true", help="allow unreviewed sites; the pack is marked DRAFT, not for sending")
    pack.add_argument("--no-capture", action="store_true", help="skip the fresh screenshot and scan")
    pack.add_argument("--embedder", choices=["clip", "thumbnail"], default="clip")
    pack.add_argument("--references", default=None, help="reference screenshots directory (default: references/)")
    pack.add_argument("--out", default="packs", help="output directory (default: packs/)")
    pack.add_argument("--html", action="store_true", help="write pack.html instead of a PDF (no Chromium needed)")
    pack.add_argument("--allow-private", action="store_true",
                      help="let the fresh capture reach private and loopback addresses (local test pages only)")
    pack.add_argument("--db", default=DEFAULT_DB)
    add_live_flag(pack)

    mark = sub.add_parser("mark", help="update a confirmed site's status after reporting it")
    mark.add_argument("id", type=int)
    mark.add_argument("status", choices=["reported", "down"])
    mark.add_argument("--note", default=None)
    mark.add_argument("--db", default=DEFAULT_DB)
    return parser


def cmd_list(args, console: Console) -> int:
    from shineeye_hunter.campaigns import FingerprintStore, cluster
    from shineeye_hunter.takedown.cases import CaseStore

    store, cases = FingerprintStore(args.db), CaseStore(args.db)
    try:
        fps, by_id = store.all(), cases.all()
    finally:
        store.close()
        cases.close()
    campaign = {m.id: c.id for c in cluster(fps) for m in c.members}
    rows = [f for f in fps if not f.official and (f.risk_score or 0) >= args.min_risk]
    if args.json:
        print(json.dumps([{"id": f.id, "host": f.host, "final_url": f.final_url, "risk_score": f.risk_score,
                           "campaign": campaign.get(f.id),
                           "status": by_id[f.id].status if f.id in by_id else "unreviewed",
                           "confirmations": by_id[f.id].confirmations if f.id in by_id else 0,
                           "pack": by_id[f.id].pack_path if f.id in by_id else None} for f in rows], indent=2))
        return 0
    if not rows:
        console.print(f"no scanned sites with risk {args.min_risk}+; scan suspects with `shineeye scan <url>`")
        return 0
    table = Table(header_style="bold")
    for col in ("ID", "Host", "Risk", "Campaign", "Status", "Reviewer", "Pack"):
        table.add_column(col, overflow="fold")
    for f in rows:
        case = by_id.get(f.id)
        status = case.progress if case else "unreviewed"
        style = {"confirmed": "bold red", "reported": "yellow", "down": "green", "rejected": "dim"}.get(status, "cyan")
        table.add_row(str(f.id), f.host, Text(str(f.risk_score), style=score_style(f.risk_score or 0)),
                      campaign.get(f.id, "-"), Text(status, style=style), case.reviewer if case else "-",
                      "yes" if case and case.pack_path else "-")
    console.print(table)
    return 0


def cmd_pack(args, console: Console) -> int:
    from shineeye_hunter.takedown.cases import CaseStore
    from shineeye_hunter.takedown.pack import PackRefused, build_pack, default_scanner

    warn_unless_live(args.live, "shineeye takedown pack",
                     "RDAP/WHOIS servers" + ("" if args.no_capture else " and the suspect site"))
    ids = list(args.ids)
    if args.all_confirmed:
        cases = CaseStore(args.db)
        try:
            ids += [i for i, c in sorted(cases.all().items()) if c.status == "confirmed" and not c.pack_path]
        finally:
            cases.close()
    if not ids:
        console.print("[bold red]error:[/] give site ids or --all-confirmed")
        return 2

    scan = None
    if not args.no_capture:
        try:
            import mmh3  # noqa: F401

            scan = default_scanner(args.embedder, args.references, args.db, public_only=not args.allow_private)
        except ImportError as exc:
            console.print(f"[yellow]note:[/] no fresh capture ({exc.name} missing: pip install -r requirements-clone.txt)")

    failures = 0
    for site_id in dict.fromkeys(ids):
        try:
            with console.status(f"building pack for site #{site_id}..."):
                result = build_pack(site_id, args.db, args.out, pdf=not args.html, draft=args.draft,
                                    capture=not args.no_capture, scan=scan)
        except PackRefused as exc:
            console.print(f"[bold red]refused:[/] {exc}")
            failures += 1
            continue
        ev = result.evidence
        label = "[bold red]DRAFT[/] " if ev.draft else ""
        console.print(f"{label}pack [cyan]{ev.pack_id}[/] for {ev.fingerprint.host}: {result.directory}")
        if result.pdf_sha256:
            console.print(f"  pdf sha256 {result.pdf_sha256}")
        if ev.scan_error:
            console.print(f"  [yellow]note:[/] {ev.scan_error}")
        for problem in (ev.registration.error if ev.registration else None, ev.hosting.error):
            if problem:
                console.print(f"  [yellow]lookup:[/] {problem}")
    if not failures:
        console.print("[dim]Nothing has been sent. Review each pack, then report and run "
                      "`shineeye takedown mark <id> reported`.[/]")
    return 1 if failures else 0


def main(argv: list[str], prog: str = "shineeye") -> int:
    args = build_parser(prog).parse_args(argv)
    console = Console()
    try:
        if args.action == "list":
            return cmd_list(args, console)
        if args.action == "pack":
            return cmd_pack(args, console)

        from shineeye_hunter.campaigns import FingerprintStore
        from shineeye_hunter.scorer import is_whitelisted
        from shineeye_hunter.takedown.cases import CaseStore

        store = FingerprintStore(args.db)
        try:
            fp = next((f for f in store.all() if f.id == args.id), None)
        finally:
            store.close()
        if fp is None:
            console.print(f"[bold red]error:[/] no scanned site #{args.id}; see `{prog} takedown list`")
            return 1
        cases = CaseStore(args.db)
        try:
            if args.action == "review":
                if args.confirm and (fp.official or is_whitelisted(fp.host)):
                    console.print(f"[bold red]error:[/] {fp.host} is an official INEC domain")
                    return 1
                case = cases.review(args.id, args.confirm, args.reviewer, args.note)
            else:
                case = cases.set_status(args.id, args.status, args.note)
        finally:
            cases.close()
        console.print(f"site #{args.id} {fp.host}: [bold]{case.progress}[/] ({case.reviewer})")
        return 0
    except ValueError as exc:
        console.print(f"[bold red]error:[/] {exc}")
        return 1
