"""`shineeye demo`: run the whole pipeline offline on fabricated sites."""

from __future__ import annotations

import argparse
import json

from rich.console import Console
from rich.markup import escape


def build_parser(prog: str) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=f"{prog} demo",
        description="Run ShineEye end to end on fabricated INEC lookalike sites, fully offline: "
                    "synthetic certificate feed, domain scoring, clone scans, campaigns, WhatsApp bot "
                    "replies, human review and a takedown evidence pack. No request leaves the machine.",
    )
    parser.add_argument("--out", default="demo_out", help="output directory (default: demo_out; replaced on each run)")
    parser.add_argument("--embedder", choices=["thumbnail", "clip"], default="thumbnail",
                        help="visual similarity model (default: thumbnail, no download; clip needs its weights cached)")
    parser.add_argument("--no-pdf", action="store_true", help="write takedown packs as HTML instead of PDF")
    parser.add_argument("--json", action="store_true", help="print the results as JSON")
    return parser


def main(argv: list[str], prog: str = "shineeye") -> int:
    args = build_parser(prog).parse_args(argv)
    console = Console()
    try:
        from shineeye_hunter.demo.run import run_demo
        from shineeye_hunter.clone import CaptureError
    except ImportError as exc:
        console.print(f"[bold red]error:[/] the demo needs the scanner and bot packages ({exc.name} is missing): "
                      "pip install -r requirements-clone.txt -r requirements-bot.txt")
        return 2
    log = (lambda _msg: None) if args.json else (lambda msg: console.print(escape(msg), highlight=False))
    if not args.json:
        console.print("[bold]ShineEye offline demo[/]: every site below is fabricated and served from local files; "
                      "network access is switched off.\n")
    try:
        result = run_demo(args.out, embedder=args.embedder, pdf=not args.no_pdf, log=log)
    except (CaptureError, ValueError) as exc:
        console.print(f"[bold red]error:[/] {escape(str(exc))}")
        return 1
    if args.json:
        print(json.dumps(result.as_dict(), indent=2, ensure_ascii=False))
        return 0
    console.print(
        f"\n[bold green]Done.[/] {result.feed_total} domains -> {len(result.hits)} flagged -> {len(result.scans)} scanned "
        f"-> {len(result.campaigns)} campaign(s) -> {len(result.packs)} pack(s) after human review. "
        f"{result.blocked_requests} page(s) tried to send data; every attempt was answered locally. "
        f"Output: {escape(str(result.out))}/"
    )
    return 0
