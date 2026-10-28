"""`shineeye bot`: simulate a WhatsApp message, run the webhook, or show counts."""

from __future__ import annotations

import argparse
import json
import logging
import os

from rich.console import Console
from rich.table import Table
from rich.text import Text

from shineeye_hunter.cli import score_style


def build_parser(prog: str) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=f"{prog} bot",
        description="ShineEye WhatsApp bot. Credentials come from environment variables only "
                    "(WHATSAPP_VERIFY_TOKEN, WHATSAPP_ACCESS_TOKEN, WHATSAPP_PHONE_NUMBER_ID, "
                    "WHATSAPP_APP_SECRET, SHINEEYE_HASH_SALT).",
    )
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--simulate", metavar="MESSAGE", help="check MESSAGE locally and print the reply the bot would send")
    mode.add_argument("--serve", action="store_true", help="run the webhook server (uvicorn)")
    mode.add_argument("--stats", action="store_true", help="print anonymous verdict counts")
    mode.add_argument("--check-translations", action="store_true", help="list missing or broken reply templates")
    parser.add_argument("--language", metavar="CODE", default=None,
                        help="--simulate: reply in this language (en, pcm, ha, yo, ig, ff, efi) instead of detecting it")
    parser.add_argument("--voice-out", metavar="FILE.ogg", default=None,
                        help="--simulate: also write the voice-note reply to FILE.ogg (needs requirements-voice.txt and ffmpeg)")
    parser.add_argument("--no-scan", action="store_true", help="--simulate: score domains only, skip page scans")
    parser.add_argument("--embedder", choices=["clip", "thumbnail"], default=None,
                        help="image embedder for page scans (default: $SHINEEYE_BOT_EMBEDDER or clip)")
    parser.add_argument("--json", action="store_true", help="--simulate/--stats: print JSON")
    parser.add_argument("--db", default=None, help="bot SQLite file (default: $SHINEEYE_BOT_DB or shineeye_bot.db)")
    parser.add_argument("--host", default="127.0.0.1", help="--serve: bind address (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8000, help="--serve: port (default: 8000)")
    return parser


def render_simulation(verdict, reply: str, console: Console) -> None:
    console.print(Text(reply), highlight=False)
    console.print()
    table = Table(title="why", title_justify="left", header_style="bold", box=None, pad_edge=False)
    table.add_column("Check")
    table.add_column("Score", justify="right")
    table.add_column("Details", style="dim", overflow="fold")
    for link in verdict.links:
        if link.official:
            table.add_row(f"link {link.host}", Text("0", style="dim"), f"official: {link.official.name} (not scanned)")
            continue
        details = list(link.domain_reasons)
        if link.scan:
            details.append(f"page scan risk {link.scan['risk_score']} (clone score {link.scan['clone_score']})")
            details += [f"  {r}" for r in link.scan.get("clone_reasons", [])]
        if link.note:
            details.append(f"note: {link.note}")
        table.add_row(f"link {link.host}", Text(str(link.risk), style=score_style(link.risk)), "\n".join(details) or "-")
    matches = "\n".join(f"+{m.points} {m.rule}" + (f" ('{m.matched}')" if m.matched else "")
                        for m in verdict.text.matches) or "-"
    table.add_row("message text", Text(str(verdict.text.score), style=score_style(verdict.text.score)), matches)
    table.add_row("reply language", "", verdict.language)
    console.print(table)


def main(argv: list[str], prog: str = "shineeye") -> int:
    args = build_parser(prog).parse_args(argv)
    console = Console()
    if args.db:
        os.environ["SHINEEYE_BOT_DB"] = args.db
    if args.embedder:
        os.environ["SHINEEYE_BOT_EMBEDDER"] = args.embedder

    try:
        from shineeye_hunter.bot.config import BotConfig
        from shineeye_hunter.bot.store import BotStore
        from shineeye_hunter.bot.translations import Translations
    except ImportError as exc:
        console.print(f"[bold red]error:[/] the bot needs extra packages ({exc.name} is missing): "
                      "pip install -r requirements-bot.txt")
        return 2

    if args.check_translations:
        problems = Translations().problems()
        for problem in problems:
            console.print(f"[yellow]{problem}[/]")
        console.print("[green]translations OK[/]" if not problems else f"{len(problems)} problem(s)")
        return 1 if problems else 0

    if args.stats:
        stats = BotStore(os.environ.get("SHINEEYE_BOT_DB", "shineeye_bot.db")).stats()
        if args.json:
            print(json.dumps(stats, indent=2))
            return 0
        table = Table(header_style="bold")
        for col in ("Day", "Verdict", "Language", "Count"):
            table.add_column(col)
        for row in stats["verdicts"]:
            table.add_row(row["day"], row["verdict"], row["language"], str(row["count"]))
        console.print(table)
        for row in stats["unique_senders"]:
            console.print(f"{row['day']}: {row['count']} unique sender(s)")
        return 0

    if args.serve:
        try:
            import uvicorn

            from shineeye_hunter.bot.app import create_app
        except ImportError as exc:
            console.print(f"[bold red]error:[/] {exc.name} is missing: pip install -r requirements-bot.txt")
            return 2
        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
        # No access log: the verification request carries the verify token in its query string.
        uvicorn.run(create_app(), host=args.host, port=args.port, access_log=False)
        return 0

    from shineeye_hunter.bot.checker import Checker, PageScanner
    from shineeye_hunter.bot.service import Bot

    # Simulation records no counts, so it needs no salt or WhatsApp credentials.
    config = BotConfig(
        db=os.environ.get("SHINEEYE_BOT_DB", "shineeye_bot.db"),
        embedder=os.environ.get("SHINEEYE_BOT_EMBEDDER", "clip"),
    )
    store = BotStore(config.db)
    scanner = None if args.no_scan else PageScanner(config.embedder)
    bot = Bot(config, checker=Checker(scanner=scanner, store=store))
    if args.language and args.language not in bot.translations.languages:
        console.print(f"[bold red]error:[/] unknown language {args.language!r}; "
                      f"choose from {', '.join(bot.translations.languages)}")
        return 2
    with console.status("checking..."):
        verdict, reply = bot.check(args.simulate, args.language)
    speech = bot.translations.speech(verdict.language, verdict.verdict, verdict.reasons)
    if args.json:
        print(json.dumps({**verdict.as_dict(), "reply": reply, "speech": speech}, indent=2, ensure_ascii=False))
    else:
        render_simulation(verdict, reply, console)
    if args.voice_out:
        return write_voice_note(bot, speech, verdict.language, args.voice_out, console)
    return 0


def write_voice_note(bot, speech: str, language: str, path: str, console: Console) -> int:
    from shineeye_hunter.bot.voice import VoiceNotes

    voices = bot.voices or VoiceNotes({code: bot.translations.voice(code) for code in bot.translations.languages})
    if language not in voices.voices:
        console.print(f"[yellow]{bot.translations.name(language)} has no voice set "
                      "(about.voice in translations.yaml); the bot replies in text only.[/]")
        return 1
    if voices.engine is None:
        console.print("[bold red]error:[/] voice replies need: pip install -r requirements-voice.txt")
        return 2
    with console.status(f"speaking with {voices.voices[language]}..."):
        try:
            audio = voices.render(speech, language)
        except Exception as exc:
            console.print(f"[bold red]error:[/] voice note failed: {exc}")
            return 2
    with open(path, "wb") as fh:
        fh.write(audio)
    console.print(f"voice note: {path} ({len(audio) // 1024} KB) says: {speech}", highlight=False)
    return 0
