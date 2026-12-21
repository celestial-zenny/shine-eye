"""Command-line entry point."""

from __future__ import annotations

import argparse
import asyncio
import sys
from collections import OrderedDict
from datetime import datetime

from rich.console import Console
from rich.table import Table
from rich.text import Text

from shineeye_hunter import __version__
from shineeye_hunter.db import DayStats, HitStore
from shineeye_hunter.scorer import FLAG_THRESHOLD, ScoreResult, score_domain
from shineeye_hunter.stream import DEFAULT_URL, iterate, stream_domains

# (domain, should be flagged)
TEST_CASES: list[tuple[str, bool]] = [
    # Known fakes
    ("pvc-inecnigeria-org.blogspot.com", True),
    ("portal.inecnigeria.recriutment.online", True),
    ("gvly.xyz", True),
    # Lookalike patterns
    ("1nec-pvc-portal.site", True),
    ("lnecnigeria.org", True),
    ("inecc-adhoc-recruitment.top", True),
    ("inecnigera.org", True),
    ("inecelectionresult.ng", True),
    ("cvr-inecnigeria.netlify.app", True),
    ("inec-voter-register.vercel.app", True),
    ("inecnigeria.org.verify-pvc.live", True),
    ("xn--nec-pvc-qog.com", True),  # Cyrillic "і"
    # Real / benign
    ("inecnigeria.org", False),
    ("cvr.inecnigeria.org", False),
    ("inecelectionresults.ng", False),
    ("inec.gov.ng", False),
    ("www.inecnigeria.org", False),
    ("google.com", False),
    ("nigeria.gov.ng", False),
    ("onlinecasino.xyz", False),
    ("marinecorps.com", False),
    ("pipelinecloud.io", False),
]


def score_style(score: int) -> str:
    if score >= 80:
        return "bold white on red"
    if score >= 60:
        return "bold red"
    if score >= FLAG_THRESHOLD:
        return "bold yellow"
    return "dim"


def render_hit(result: ScoreResult, new: bool = True) -> Text:
    line = Text()
    line.append(datetime.now().strftime("%H:%M:%S "), style="dim")
    line.append(f" {result.score:>3} ", style=score_style(result.score))
    line.append(" ")
    line.append(result.domain, style="bold cyan" if new else "cyan")
    line.append("  " + "; ".join(result.reasons), style="dim")
    return line


def run_test_mode(console: Console) -> int:
    table = Table(title="shineeye-hunter self-test", header_style="bold")
    table.add_column("Domain", style="cyan", overflow="fold")
    table.add_column("Expected")
    table.add_column("Score", justify="right")
    table.add_column("Verdict")
    table.add_column("Result")
    table.add_column("Reasons", style="dim", overflow="fold")

    failures = 0
    for domain, should_flag in TEST_CASES:
        result = score_domain(domain)
        ok = result.flagged == should_flag
        failures += not ok
        table.add_row(
            result.domain if result.domain == domain else f"{domain}\n({result.domain})",
            "FAKE" if should_flag else "REAL",
            Text(str(result.score), style=score_style(result.score)),
            "flagged" if result.flagged else "clean",
            Text("PASS", style="bold green") if ok else Text("FAIL", style="bold red"),
            "; ".join(result.reasons),
        )
    console.print(table)
    passed = len(TEST_CASES) - failures
    style = "bold green" if failures == 0 else "bold red"
    console.print(f"{passed}/{len(TEST_CASES)} passed", style=style)
    return 0 if failures == 0 else 1


async def hunt(args: argparse.Namespace, console: Console) -> None:
    store = HitStore(args.db)
    from shineeye_hunter.official_watch import OfficialCertWatch, official_parent

    watch = OfficialCertWatch(store.conn, ledger_db=args.db)
    # Daily totals for the dashboard, from the live feed only: a file of test domains is not "checked today".
    stats = None if args.input else DayStats(store.conn)
    recent: OrderedDict[str, None] = OrderedDict()  # cert renewals repeat a lot
    processed = flagged = 0

    def status(msg: str) -> None:
        console.print(f"[dim]{datetime.now():%H:%M:%S}[/]  [blue]{msg}[/]")

    if args.input:
        handle = sys.stdin if args.input == "-" else open(args.input, encoding="utf-8")
        source = iterate(line.strip() for line in handle)
        status(f"reading domains from {'stdin' if args.input == '-' else args.input}")
    else:
        source = stream_domains(args.url, on_status=status)
        status(f"connecting to {args.url}")

    with console.status("waiting for certificates...") as spinner:
        try:
            async for domain in source:
                processed += 1
                if processed % 500 == 0:
                    spinner.update(f"{processed:,} domains scanned, {flagged} flagged")
                key = domain.lower()
                if official_parent(key) is not None:
                    # Certificates for INEC's own names: recorded, never resolved or opened.
                    alert = watch.observe(key, getattr(domain, "issuer", None))
                    if alert:
                        status(f"official-domain alert for reviewers: {alert['kind']} {alert['name']}")
                if key in recent:
                    continue
                recent[key] = None
                if len(recent) > 50_000:
                    recent.popitem(last=False)

                result = score_domain(domain)
                if stats is not None:
                    stats.add(result.score)
                if result.score < args.min_score:
                    continue
                new = store.save(result)
                if new:
                    flagged += 1
                if new or args.show_repeats:
                    console.print(render_hit(result, new))
        finally:
            if stats is not None:
                stats.flush()
            store.close()
    status(f"done: {processed:,} domains scanned, {flagged} new hits saved to {args.db}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="shineeye-hunter",
        description="Watch Certificate Transparency for INEC lookalike domains.",
        epilog="page scanning: shineeye scan URL  |  shineeye references add URL  |  shineeye campaigns list/show  |  shineeye bot --simulate MESSAGE  |  shineeye statements list/fetch/check  |  shineeye hits list/dismiss  |  shineeye watchlist report  |  shineeye takedown list/review/pack  |  shineeye sync  |  shineeye demo (offline end-to-end run)  (see --help on each)",
    )
    parser.add_argument("--test", action="store_true", help="score built-in fake/real domains and print a pass/fail table")
    parser.add_argument("--score", nargs="+", metavar="DOMAIN", help="score the given domains and exit")
    parser.add_argument("--url", default=DEFAULT_URL, help=f"certstream websocket URL (default: {DEFAULT_URL})")
    parser.add_argument("--input", metavar="FILE", help="read domains from FILE ('-' for stdin) instead of certstream")
    parser.add_argument("--db", default="shineeye_hits.db", help="SQLite file for hits (default: shineeye_hits.db)")
    parser.add_argument("--min-score", type=int, default=FLAG_THRESHOLD, help=f"minimum score to save/print (default: {FLAG_THRESHOLD})")
    parser.add_argument("--show-repeats", action="store_true", help="also print domains already in the database")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser


SUBCOMMANDS = {"scan", "references", "campaigns"}


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] == "demo":
        from shineeye_hunter import demo_cli

        return demo_cli.main(argv[1:])
    if argv and argv[0] == "scanner":
        from shineeye_hunter import scanner_cli

        return scanner_cli.main(argv[1:])
    if argv and argv[0] == "backfill":
        from shineeye_hunter import backfill_cli

        return backfill_cli.main(argv[1:])
    if argv and argv[0] == "sync":
        from shineeye_hunter import sync_cli

        return sync_cli.main(argv[1:])
    if argv and argv[0] == "registry":
        from shineeye_hunter import registry_cli

        return registry_cli.main(argv[1:])
    if argv and argv[0] == "watchlist":
        from shineeye_hunter import watchlist_cli

        return watchlist_cli.main(argv[1:])
    if argv and argv[0] == "trainer":
        from shineeye_hunter import trainer_cli

        return trainer_cli.main(argv[1:])
    if argv and argv[0] == "ledger":
        from shineeye_hunter import ledger_cli

        return ledger_cli.main(argv[1:])
    if argv and argv[0] == "hits":
        from shineeye_hunter import hits_cli

        return hits_cli.main(argv[1:])
    if argv and argv[0] == "statements":
        from shineeye_hunter import statements_cli

        return statements_cli.main(argv[1:])
    if argv and argv[0] == "takedown":
        from shineeye_hunter import takedown_cli

        return takedown_cli.main(argv[1:])
    if argv and argv[0] == "bot":
        from shineeye_hunter import bot_cli

        return bot_cli.main(argv[1:])
    if argv and argv[0] == "campaigns":
        from shineeye_hunter import campaigns_cli

        return campaigns_cli.main(argv[1:])
    if argv and argv[0] in SUBCOMMANDS:
        # Imported lazily: the page scanner pulls in Playwright and torch.
        from shineeye_hunter import scan_cli

        return scan_cli.main(argv)

    args = build_parser().parse_args(argv)
    console = Console()

    if args.test:
        return run_test_mode(console)

    if args.score:
        for domain in args.score:
            console.print(render_hit(score_domain(domain)))
        return 0

    try:
        asyncio.run(hunt(args, console))
    except KeyboardInterrupt:
        console.print("\n[dim]stopped[/]")
    return 0
