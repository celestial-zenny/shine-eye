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
    mode.add_argument("--simulate-image", metavar="FILE",
                      help="read the text in a screenshot (JPEG/PNG) with Azure Document Intelligence and print "
                           "the reply (needs AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT and _KEY)")
    mode.add_argument("--serve", action="store_true", help="run the webhook server (uvicorn)")
    mode.add_argument("--stats", action="store_true", help="print anonymous verdict counts")
    mode.add_argument("--set-telegram-webhook", metavar="URL",
                      help="point Telegram at URL (https://.../telegram) with $TELEGRAM_WEBHOOK_SECRET; "
                           "needs $TELEGRAM_BOT_TOKEN")
    mode.add_argument("--check-translations", action="store_true", help="list missing or broken reply templates")
    mode.add_argument("--clips-script", metavar="CODE",
                      help="write the recording script for a language (every sentence a speaker records)")
    mode.add_argument("--clips-check", action="store_true",
                      help="show which voice clips are recorded, missing, too long or too quiet")
    parser.add_argument("--out", default="recording-scripts",
                        help="--clips-script: folder for the script files (default: recording-scripts)")
    parser.add_argument("--voices", default=None,
                        help="recorded clips folder (default: $SHINEEYE_VOICES_DIR or voices/ in the repo)")
    parser.add_argument("--language", metavar="CODE", default=None,
                        help="--simulate: reply in this language (en, pcm, ha, yo, ig, ff, efi) instead of detecting it")
    parser.add_argument("--voice-out", metavar="FILE.ogg", default=None,
                        help="--simulate: also write the voice-note reply to FILE.ogg (needs requirements-voice.txt and ffmpeg)")
    parser.add_argument("--answers", metavar="1,2,...", default=None,
                        help='--simulate quiz: answers to play the round with (1 = real, 2 = fake); '
                             "without it, you are asked in the terminal")
    parser.add_argument("--no-scan", action="store_true", help="--simulate: score domains only, skip page scans")
    parser.add_argument("--live", action="store_true",
                        help="--simulate: open forwarded links for a page scan (off unless this or SHINEEYE_LIVE_FETCH=1)")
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
    if verdict.statement is not None:
        st = verdict.statement
        lines = [f"{st.status} (topic {st.topic:.2f}{', formal announcement' if st.formal else ''})"]
        if st.statement:
            lines.append(st.statement.title)
        if st.changed:
            lines.append(f"not in the release: {', '.join(st.changed)}")
        table.add_row("INEC press releases", "", "\n".join(lines))
    table.add_row("reply language", "", verdict.language)
    console.print(table)


def set_telegram_webhook(url: str, console, http=None) -> int:
    """setWebhook with the secret from the environment. Never prints the token or the secret."""
    from shineeye_hunter.bot import telegram as tg

    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    secret = os.environ.get("TELEGRAM_WEBHOOK_SECRET", "").strip()
    if not tg.valid_token(token):
        console.print("[bold red]error:[/] set TELEGRAM_BOT_TOKEN first (read -rs TELEGRAM_BOT_TOKEN; export it)")
        return 2
    if not tg.valid_secret(secret):
        console.print("[bold red]error:[/] TELEGRAM_WEBHOOK_SECRET must be 16 to 256 of A-Z, a-z, 0-9, _ and - "
                      "(for example: openssl rand -hex 32)")
        return 2
    if not url.rstrip("/").endswith("/telegram"):
        console.print("[bold red]error:[/] the URL must end in /telegram, for example https://<bot host>/telegram")
        return 2
    try:
        client = tg.TelegramClient(token, http=http)
        client.set_webhook(url.rstrip("/"), secret)
        me = client.get_me()
    except ValueError as exc:
        console.print(f"[bold red]error:[/] {exc}")
        return 2
    except Exception as exc:  # the exception text can hold the URL, which holds the token
        console.print(f"[bold red]error:[/] Telegram refused the request ({type(exc).__name__})")
        return 1
    console.print(f"[green]Telegram webhook set.[/] Bot username: @{me.get('username')}. "
                  "Set SHINEEYE_TELEGRAM_USERNAME to that name on the dashboard to show its button.")
    return 0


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

    if args.voices:
        os.environ["SHINEEYE_VOICES_DIR"] = args.voices

    if args.clips_script:
        return write_clips_script(Translations(), args.clips_script, args.out, console)

    if args.clips_check:
        return check_clips(Translations(), console)

    if args.check_translations:
        problems = Translations().problems()
        for problem in problems:
            console.print(f"[yellow]{problem}[/]")
        console.print("[green]translations OK[/]" if not problems else f"{len(problems)} problem(s)")
        return 1 if problems else 0

    if args.set_telegram_webhook:
        return set_telegram_webhook(args.set_telegram_webhook, console)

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

    from shineeye_hunter.bot.quiz import start_audience

    if args.simulate and start_audience(args.simulate):
        return simulate_quiz(args.simulate, args.answers, args.language or "en", console)

    from shineeye_hunter.bot.checker import Checker, PageScanner
    from shineeye_hunter.bot.service import Bot
    from shineeye_hunter.bot.statements import BUNDLED as BUNDLED_STATEMENTS
    from shineeye_hunter.bot.statements import StatementLibrary

    # Simulation records no counts, so it needs no salt or WhatsApp credentials.
    config = BotConfig(
        db=os.environ.get("SHINEEYE_BOT_DB", "shineeye_bot.db"),
        embedder=os.environ.get("SHINEEYE_BOT_EMBEDDER", "clip"),
        statements=os.environ.get("SHINEEYE_STATEMENTS", "1").strip().lower() not in {"0", "false", "no", "off"},
        statements_file=os.environ.get("SHINEEYE_STATEMENTS_FILE", "").strip(),
    )
    store = BotStore(config.db)
    live = args.live or os.environ.get("SHINEEYE_LIVE_FETCH", "").strip().lower() in {"1", "true", "yes", "on"}
    scanner = PageScanner(config.embedder) if live and not args.no_scan else None
    statements = StatementLibrary.load(BUNDLED_STATEMENTS, config.statements_path) if config.statements else None
    bot = Bot(config, checker=Checker(scanner=scanner, store=store, statements=statements))
    if args.language and args.language not in bot.translations.languages:
        console.print(f"[bold red]error:[/] unknown language {args.language!r}; "
                      f"choose from {', '.join(bot.translations.languages)}")
        return 2
    text = args.simulate
    if args.simulate_image:
        text = read_screenshot(args.simulate_image, console)
        if text is None:
            return 2
        if not text:
            return 1
    with console.status("checking..."):
        verdict, reply = bot.check(text, args.language, screenshot=bool(args.simulate_image))
    speech = bot.translations.speech(verdict.language, verdict.verdict, verdict.reasons)
    clips = bot.translations.speech_clips(verdict.verdict, verdict.reasons)
    if args.json:
        print(json.dumps({**verdict.as_dict(), "reply": reply, "speech": speech}, indent=2, ensure_ascii=False))
    else:
        render_simulation(verdict, reply, console)
    if args.voice_out:
        return write_voice_note(bot, speech, verdict.language, args.voice_out, console, clips)
    return 0


def simulate_quiz(start: str, answers: str | None, language: str, console: Console) -> int:
    """Play one "Spot the fake" round in the terminal, on a throwaway database (nothing is kept)."""
    import tempfile

    from shineeye_hunter.bot.config import BotConfig
    from shineeye_hunter.bot.service import Bot
    from shineeye_hunter.bot.whatsapp import IncomingMessage

    given = [a.strip() for a in answers.split(",")] if answers else None
    with tempfile.TemporaryDirectory() as tmp:
        config = BotConfig(db=f"{tmp}/quiz.db", hash_salt=b"simulate", scan=False, reply_mode="text",
                           statements=False)
        bot = Bot(config)
        if language != "en":
            bot.store.set_language(bot.who(IncomingMessage("x", "simulator", "text", "")), language)

        def say(text: str, n: int) -> str:
            reply = bot.respond(IncomingMessage(f"sim-{n}", "simulator", "text", text))
            console.print(reply.text, markup=False, highlight=False)
            if reply.buttons:
                console.print("[dim]buttons: " + " | ".join(t for _, t in reply.buttons) + "[/]")
            console.print()
            return reply.text

        out = say(start, 0)
        n = 0
        while bot.store.quiz_get(bot.who(IncomingMessage("x", "simulator", "text", ""))) is not None:
            n += 1
            if given is not None:
                if n > len(given):
                    console.print("[yellow]not enough --answers for the round[/]")
                    return 1
                answer = given[n - 1]
            else:
                answer = input("your answer (1 = real, 2 = fake): ")
            console.print(f"[bold]> {answer}[/]")
            out = say(answer, n)
        return 0 if out else 1


def read_screenshot(path: str, console: Console) -> str | None:
    """OCR text of a local screenshot, or None (with a message) if it can't be read."""
    from pathlib import Path

    from shineeye_hunter.bot.ocr import DocumentReader, OcrUnavailable

    endpoint = os.environ.get("AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT", "").strip()
    key = os.environ.get("AZURE_DOCUMENT_INTELLIGENCE_KEY", "").strip()
    if not endpoint or not key:
        console.print("[bold red]error:[/] set AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT and "
                      "AZURE_DOCUMENT_INTELLIGENCE_KEY (see docs/azure.md, 6.1)")
        return None
    suffix = Path(path).suffix.lower()
    mime = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png"}.get(suffix, "")
    try:
        with console.status("reading the screenshot..."):
            text = DocumentReader(endpoint, key).read(Path(path).read_bytes(), mime)
    except (OSError, OcrUnavailable, ValueError) as exc:
        console.print(f"[bold red]error:[/] {exc}")
        return None
    console.print(f"[dim]Text read from the screenshot:[/]\n{text or '(none)'}\n")
    if not text:
        console.print("[yellow]No text found; the bot would ask for the message text instead.[/]")
    return text


def write_voice_note(bot, speech: str, language: str, path: str, console: Console, clips=()) -> int:
    from shineeye_hunter.bot.voice import ClipLibrary, VoiceNotes

    voices = bot.voices or VoiceNotes({code: bot.translations.voice(code) for code in bot.translations.languages},
                                      clips=ClipLibrary())
    if voices.recorded(language, clips):
        how = "recorded voices"
    else:
        if language not in voices.voices:
            console.print(f"[yellow]{bot.translations.name(language)} has no recordings for this reply and no "
                          "voice model (about.voice in translations.yaml); the bot replies in text only.[/]")
            return 1
        if voices.engine is None:
            console.print("[bold red]error:[/] this reply isn't fully recorded yet, and the model voice needs: "
                          "pip install -r requirements-voice.txt")
            return 2
        how = voices.voices[language]
    with console.status(f"speaking with {how}..."):
        try:
            audio = voices.render(speech, language, clips)
        except Exception as exc:
            console.print(f"[bold red]error:[/] voice note failed: {exc}")
            return 2
    with open(path, "wb") as fh:
        fh.write(audio)
    console.print(f"voice note: {path} ({len(audio) // 1024} KB, {how})", highlight=False)
    return 0


def write_clips_script(translations, lang: str, out: str, console: Console) -> int:
    """Markdown for the speaker plus a CSV, one row per clip to record."""
    import csv
    from pathlib import Path

    if lang not in translations.languages:
        console.print(f"[bold red]error:[/] unknown language {lang!r}; choose from {', '.join(translations.languages)}")
        return 2
    rows = translations.clip_script(lang)
    folder = Path(out)
    folder.mkdir(parents=True, exist_ok=True)
    name = translations.name(lang)
    md = [f"# ShineEye voice recording script: {name}", "",
          "Thank you for lending ShineEye your voice. Each line below is one short recording.", "",
          "**How to record**", "",
          "1. Find a quiet room (no fan, generator or TV). Hold the phone about a hand's width from your mouth.",
          "2. Use your phone's voice recorder. Record **one sentence per file**.",
          "3. Speak calmly and clearly, like you are warning a friend. Leave a short pause before and after.",
          "4. Name each file exactly as shown in **File** (any audio format is fine, e.g. `verdict_DANGEROUS.m4a`).",
          "5. Read numbers and short forms naturally: say P-V-C, B-V-N letter by letter, and \"inecnigeria dot org\".",
          "6. Lines marked **translate** are written in English: say them naturally in your language.",
          "", "| # | File | Say this |", "|---|------|----------|"]
    for i, row in enumerate(rows, 1):
        text = row["text"] + ("  **(translate)**" if row["translate"] else "")
        md.append(f"| {i} | `{row['file']}` | {text} |")
    md += ["", f"Send the files back to the ShineEye team. They go in `voices/{lang}/`."]
    md_path = folder / f"{lang}.md"
    md_path.write_text("\n".join(md) + "\n", encoding="utf-8")
    csv_path = folder / f"{lang}.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["file", "clip_id", "text", "translate"])
        for row in rows:
            writer.writerow([row["file"], row["clip_id"], row["text"], "yes" if row["translate"] else ""])
    console.print(f"{name}: {len(rows)} clips to record -> {md_path} and {csv_path}")
    return 0


def check_clips(translations, console: Console) -> int:
    from shineeye_hunter.bot.voice import MAX_CLIP_SECONDS, QUIET_PEAK, ClipLibrary

    library = ClipLibrary()
    console.print(f"voice clips folder: {library.root}")
    table = Table(header_style="bold")
    for col in ("Language", "Recorded", "Missing", "Problems"):
        table.add_column(col, overflow="fold")
    any_problem = False
    for lang in translations.languages:
        rows = translations.clip_script(lang)
        expected = {row["file"] for row in rows}
        missing, problems, recorded = [], [], 0
        for row in rows:
            try:
                info = library.info(lang, row["clip_id"])
            except Exception as exc:  # unreadable file
                problems.append(f"{row['file']}: can't read ({type(exc).__name__})")
                continue
            if info is None:
                missing.append(row["file"])
                continue
            recorded += 1
            if info.seconds > MAX_CLIP_SECONDS:
                problems.append(f"{row['file']}: too long ({info.seconds:.0f}s)")
            if info.peak < QUIET_PEAK:
                problems.append(f"{row['file']}: too quiet")
        extra = [p.name for p in library.recorded(lang) if p.stem not in expected]
        problems += [f"{name}: unknown file name" for name in extra]
        any_problem = any_problem or bool(problems)
        table.add_row(translations.name(lang), f"{recorded}/{len(rows)}",
                      ", ".join(missing) if 0 < len(missing) < len(rows) else ("none" if not missing else "all"),
                      "\n".join(problems) or "-")
    console.print(table)
    console.print("Replies use recorded voices when every sentence is recorded; "
                  "otherwise the model voice, then text.")
    return 1 if any_problem else 0
