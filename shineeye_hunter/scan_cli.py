"""`shineeye scan <url>` and `shineeye references add <url>`."""

from __future__ import annotations

import argparse
import json
import shutil
import tempfile
from pathlib import Path

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from shineeye_hunter.livefetch import add_live_flag, warn_unless_live
from shineeye_hunter.cli import score_style


def build_parser(prog: str) -> argparse.ArgumentParser:
    from shineeye_hunter.clone import DEFAULT_REFERENCES, DEFAULT_TIMEOUT

    parser = argparse.ArgumentParser(prog=prog)
    sub = parser.add_subparsers(dest="command", required=True)

    scan = sub.add_parser("scan", help="screenshot a URL and score it as an INEC clone")
    scan.add_argument("url")
    scan.add_argument("--references", default=str(DEFAULT_REFERENCES), help="directory of genuine INEC screenshots (default: references/)")
    scan.add_argument("--embedder", choices=["clip", "thumbnail"], default="clip", help="image embedder (default: clip, open_clip ViT-B-32)")
    scan.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT, help=f"page load budget in seconds (default: {DEFAULT_TIMEOUT:g})")
    scan.add_argument("--screenshot", metavar="PATH", help="also save the full-page screenshot to PATH")
    scan.add_argument("--json", action="store_true", help="print the result as JSON")
    scan.add_argument("--db", default="shineeye_hits.db", help="SQLite file for kit fingerprints (default: shineeye_hits.db)")
    scan.add_argument("--no-save", action="store_true", help="do not store the page's kit fingerprint")
    scan.add_argument("--allow-private", action="store_true",
                      help="let the page reach private and loopback addresses (only for local test pages; "
                           "by default the browser can reach public addresses only)")
    add_live_flag(scan)
    scan.add_argument("--screenshots", default="screenshots", metavar="DIR",
                      help="keep the screenshot as DIR/<site id>.png for `shineeye sync` (default: screenshots/)")

    refs = sub.add_parser("references", help="manage reference screenshots")
    refs_sub = refs.add_subparsers(dest="action", required=True)
    add = refs_sub.add_parser("add", help="screenshot a genuine INEC page into the references directory")
    add.add_argument("url")
    add.add_argument("--name", help="file name without extension (default: derived from the URL)")
    add.add_argument("--references", default=str(DEFAULT_REFERENCES))
    add.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT)
    add.add_argument("--force", action="store_true", help="allow a page that is not on an official INEC domain")
    add.add_argument("--db", default="shineeye_hits.db", help="also store the page's fingerprint here, so campaigns ignore what clones copy from INEC")
    return parser


def render_scan(result, console: Console) -> None:
    head = Text()
    head.append(f" {result.risk_score:>3} ", style=score_style(result.risk_score))
    head.append(f"  {result.verdict} RISK  ", style="bold")
    head.append(result.final_url, style="cyan")

    table = Table(show_header=True, header_style="bold", box=None, pad_edge=False)
    table.add_column("Component")
    table.add_column("Score", justify="right")
    table.add_column("Reasons", style="dim", overflow="fold")
    table.add_row(f"domain ({result.domain})", Text(str(result.domain_score), style=score_style(result.domain_score)),
                  "\n".join(result.domain_reasons) or "-")
    table.add_row("clone", Text(str(result.clone.clone_score), style=score_style(result.clone.clone_score)),
                  "\n".join(result.clone.reasons) or "-")

    console.print(Panel(table, title=head, title_align="left", expand=False))
    for note in result.notes:
        console.print(f"  [blue]note:[/] {note}")
    if result.fingerprint_id is not None:
        console.print(f"  [blue]site id:[/] #{result.fingerprint_id} "
                      f"(confirm a fake with `shineeye takedown review {result.fingerprint_id} --confirm --reviewer NAME`)")
    if result.campaign:
        c = result.campaign
        console.print(f"  [magenta]campaign:[/] part of [bold]{c['id']}[/] with {c['sites'] - 1} other site(s), "
                      f"confidence {c['confidence']} ({'; '.join(c['reasons'][:2])})")


def main(argv: list[str], prog: str = "shineeye") -> int:
    console = Console()
    try:
        import mmh3  # noqa: F401  (favicon hashes for kit fingerprints)

        from shineeye_hunter.clone import CaptureError, add_reference, scan_url
    except ImportError as exc:
        console.print(
            f"[bold red]error:[/] page scanning needs extra packages ({exc.name} is missing): "
            "pip install -r requirements-clone.txt && playwright install chromium"
        )
        return 2
    args = build_parser(prog).parse_args(argv)

    try:
        if args.command == "scan":
            warn_unless_live(args.live, "shineeye scan", "the suspect site")
            with tempfile.TemporaryDirectory() as tmp:
                shot = Path(args.screenshot) if args.screenshot else Path(tmp) / "shot.png"
                with console.status(f"loading {args.url}..."):
                    result = scan_url(
                        args.url,
                        references=args.references,
                        embedder=args.embedder,
                        timeout=args.timeout,
                        public_only=not args.allow_private,
                        screenshot_path=shot,
                        db=None if args.no_save else args.db,
                    )
                if result.fingerprint_id is not None and shot.is_file():
                    keep = Path(args.screenshots) / f"{result.fingerprint_id}.png"
                    keep.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(shot, keep)
            if args.json:
                print(json.dumps(result.as_dict(), indent=2))
            else:
                render_scan(result, console)
            return 0

        path = add_reference(
            args.url, references=args.references, name=args.name,
            timeout=args.timeout, allow_unofficial=args.force, db=args.db,
        )
        console.print(f"saved reference [cyan]{path}[/]")
        return 0
    except (CaptureError, ValueError, RuntimeError) as exc:
        console.print(f"[bold red]error:[/] {exc}")
        return 2
