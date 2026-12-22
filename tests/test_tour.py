"""The /tour page shows a real bot reply to a made-up message; this keeps it true."""

import json
from pathlib import Path

from shineeye_hunter.bot.checker import Checker
from shineeye_hunter.cli import main

TOUR = Path(__file__).resolve().parent.parent / "dashboard" / "lib" / "tour.json"


def test_tour_bot_reply_matches_the_bot(capsys):
    data = json.loads(TOUR.read_text(encoding="utf-8"))
    assert data["message"].count(".example") == 1
    assert Checker(scanner=None).check(data["message"]).verdict == data["verdict"]
    try:
        main(["bot", "--simulate", data["message"], "--no-scan"])
    except SystemExit as e:
        assert not e.code
    text = " ".join(capsys.readouterr().out.replace("*", "").replace("_", "").split())
    for line in data["reply"]:
        assert line in text, line
