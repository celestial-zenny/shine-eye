"""`shineeye trainer check | export | kit`: the "Spot the fake" lessons."""

from __future__ import annotations

import argparse
import json
from html import escape
from pathlib import Path

from rich.console import Console

from shineeye_hunter import trainer

DASHBOARD_JSON = Path(__file__).resolve().parent.parent / "dashboard" / "lib" / "lessons.json"


def build_parser(prog: str) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog=f"{prog} trainer", description='the "Spot the fake" lessons')
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("check", help="validate lessons.yaml (official addresses, reserved names, 1 to 2 clues, en and pcm)")
    e = sub.add_parser("export", help="write the lessons for the dashboard's /learn page")
    e.add_argument("--out", default=str(DASHBOARD_JSON))
    k = sub.add_parser("kit", help="a printable PDF (or HTML) kit for one audience, answers at the back")
    k.add_argument("--audience", choices=trainer.AUDIENCES, required=True)
    k.add_argument("--language", choices=trainer.LANGUAGES, default="en")
    k.add_argument("--out", required=True, help="kit.pdf, or kit.html for the HTML only (no browser needed)")
    return parser


def export_json(lessons) -> str:
    return json.dumps(trainer.export(lessons), indent=1, ensure_ascii=False) + "\n"


KIT_CSS = """
body { font-family: "Noto Sans", Arial, sans-serif; color: #15201b; font-size: 12pt; line-height: 1.45; }
h1 { font-size: 20pt; margin: 0 0 4pt; } h2 { font-size: 14pt; margin: 18pt 0 6pt; }
.note { color: #44524b; font-size: 10pt; }
.card { border: 1.5pt solid #1f5c46; border-radius: 6pt; padding: 10pt 12pt; margin: 10pt 0; page-break-inside: avoid; }
.card .q { font-weight: 700; color: #1f5c46; }
.card .scenario { margin: 6pt 0; font-size: 12.5pt; }
.tick { margin-top: 6pt; } .tick span { display: inline-block; border: 1pt solid #555; width: 11pt; height: 11pt;
  vertical-align: middle; margin: 0 4pt 0 12pt; }
.answers { page-break-before: always; }
.answers li { margin-bottom: 8pt; page-break-inside: avoid; }
"""


def kit_html(lessons, audience: str, lang: str = "en") -> str:
    chosen = [l for l in lessons if l.audience == audience]
    label = trainer.AUDIENCE_LABELS[audience]
    cards = "".join(
        f"<div class='card'><div class='q'>{i}. Real or fake?</div>"
        f"<div class='scenario'>“{escape(l.text('scenario', lang))}”</div>"
        f"<div class='tick'>Real<span></span> Fake<span></span></div></div>"
        for i, l in enumerate(chosen, 1))
    answers = "".join(
        f"<li><b>{escape(l.answer.capitalize())}.</b> "
        + " ".join(escape(c) for c in l.clue_texts(lang))
        + f"<br><i>Habit:</i> {escape(l.text('habit', lang))}</li>" for l in chosen)
    return ("<!doctype html><html><head><meta charset='utf-8'><title>Spot the fake: "
            f"{escape(label)}</title><style>{KIT_CSS}</style></head><body>"
            f"<h1>Spot the fake</h1><p><b>For {escape(label.lower())}.</b> Each card is a message like ones going round "
            "at election time. Tick real or fake, then check the answers at the back.</p>"
            "<p class='note'>Every example here is made up. Links in the fake ones use reserved names that lead "
            "nowhere. From Team ShineEye, a volunteer project; not INEC. INEC's website is inecnigeria.org. "
            "Under 18? Do this with a parent, guardian or teacher.</p>"
            f"{cards}<section class='answers'><h2>Answers</h2><ol>{answers}</ol>"
            "<p class='note'>Got a message you are not sure about? Forward it to ShineEye to check, or type "
            "inecnigeria.org yourself.</p></section></body></html>")


def main(argv: list[str], prog: str = "shineeye") -> int:
    args = build_parser(prog).parse_args(argv)
    console = Console()
    try:
        lessons = trainer.load()
    except ValueError as exc:
        console.print(f"[bold red]error:[/] {exc}")
        return 1
    if args.action == "check":
        counts = {a: sum(1 for l in lessons if l.audience == a) for a in trainer.AUDIENCES}
        console.print(f"[green]{len(lessons)} lessons OK[/]: " + ", ".join(f"{a} {n}" for a, n in counts.items()))
        return 0
    if args.action == "export":
        Path(args.out).write_text(export_json(lessons), encoding="utf-8")
        console.print(f"wrote {args.out}")
        return 0
    html = kit_html(lessons, args.audience, args.language)
    out = Path(args.out)
    if out.suffix.lower() == ".html":
        out.write_text(html, encoding="utf-8")
    else:
        from shineeye_hunter.takedown.pack import html_to_pdf

        out.write_bytes(html_to_pdf(html, footer=f"Spot the fake: {trainer.AUDIENCE_LABELS[args.audience]}"))
    console.print(f"wrote {out}")
    return 0
