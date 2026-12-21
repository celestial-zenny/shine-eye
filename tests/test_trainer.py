""""Spot the fake" trainer: lessons, the chat quiz (WhatsApp and Telegram), the kit, and what is kept."""

import json
import random
import re
import sqlite3
import sys
from pathlib import Path

import pytest

pytest.importorskip("yaml")

from shineeye_hunter import trainer, trainer_cli
from shineeye_hunter.bot import quiz as quizmod
from shineeye_hunter.bot.config import BotConfig
from shineeye_hunter.bot.service import Bot, trainer_path
from shineeye_hunter.bot.store import BotStore
from shineeye_hunter.bot.whatsapp import IncomingMessage, parse_messages
from shineeye_hunter.official import official_domains

LESSONS = trainer.load()
ROOT = Path(__file__).resolve().parent.parent


class Sender:
    def __init__(self):
        self.sent = []

    def send_text(self, to, body, reply_to=None):
        self.sent.append(("text", body))

    def send_buttons(self, to, body, buttons, reply_to=None):
        self.sent.append(("buttons", body, tuple(buttons)))


def make_bot(tmp_path, seed=7):
    config = BotConfig(db=str(tmp_path / "bot.db"), hash_salt=b"salt", scan=False, reply_mode="text", statements=False)
    bot = Bot(config, sender=Sender())
    bot.quiz.rng = random.Random(seed)
    return bot


def msg(text, n=0, sender="2348011112222", kind="text", channel="whatsapp"):
    return IncomingMessage(f"id-{n}-{text}", sender, kind, text, channel=channel)


# --- lessons ---------------------------------------------------------------------------------------

def test_lessons_validate_six_per_audience():
    assert len(LESSONS) == 24
    for audience in trainer.AUDIENCES:
        assert sum(1 for l in LESSONS if l.audience == audience) == 6
    assert trainer.validate(LESSONS) == []


def test_real_answers_point_only_at_official_inec_addresses():
    official = {d.domain for d in official_domains()}
    for lesson in LESSONS:
        for lang in trainer.LANGUAGES:
            hosts = trainer.hosts_in(lesson.text("scenario", lang))
            if lesson.answer == "real":
                assert hosts and set(hosts) <= official, lesson.id


def test_no_real_non_inec_domain_anywhere():
    official = {d.domain for d in official_domains()}
    for lesson in LESSONS:
        texts = [lesson.text(f, lang) for f in ("scenario", "habit") for lang in trainer.LANGUAGES]
        texts += [c for lang in trainer.LANGUAGES for c in lesson.clue_texts(lang)]
        for host in (h for t in texts for h in trainer.hosts_in(t)):
            assert host in official or host.endswith(trainer.RESERVED_TLDS), (lesson.id, host)


def test_no_party_or_candidate_and_only_fake_numbers():
    raw = (ROOT / "shineeye_hunter/trainer/data/lessons.yaml").read_text()
    for party in ("APC", "PDP", "LP", "NNPP", "APGA", "ADC", "SDP", "YPP", "ZLP", "PRP", "Labour Party"):
        assert not re.search(rf"\b{party}\b", raw), party
    for number in re.findall(r"\b\d{10,11}\b|\b0800 \d{3} \d{4}\b", raw):
        assert set(number.replace(" ", "")) <= {"0", "8"}, number


def test_validator_catches_bad_lessons():
    bad_real = trainer.Lesson("x1", "voter", "real", {"en": "Go to inec-help.xyz", "pcm": "Go inec-help.xyz"},
                              ({"en": "c", "pcm": "c"},), {"en": "h", "pcm": "h"})
    bad_fake = trainer.Lesson("x2", "voter", "fake", {"en": "Pay at https://real-site.com/pay", "pcm": "x"},
                              ({"en": "c", "pcm": "c"},) * 3, {"en": "h", "pcm": ""})
    problems = " ".join(trainer.validate(list(LESSONS) + [bad_real, bad_fake]))
    assert "inec-help.xyz" in problems and "real-site.com" in problems
    assert "1 or 2 clues" in problems and "habit has no pcm" in problems


def test_dashboard_copy_matches_the_yaml():
    bundled = (ROOT / "dashboard/lib/lessons.json").read_text(encoding="utf-8")
    assert bundled == trainer_cli.export_json(LESSONS), "run: shineeye trainer export"


# --- the chat quiz ------------------------------------------------------------------------------------

def play(bot, answers, start="quiz staff", channel="whatsapp"):
    bot.handle(msg(start, 0, channel=channel))
    for n, a in enumerate(answers, 1):
        bot.handle(msg(a, n, channel=channel))
    return bot.client(msg("x", channel=channel)).sent


def test_a_full_round_on_whatsapp_with_buttons(tmp_path):
    bot = make_bot(tmp_path)
    sent = play(bot, ["2", "1", "fake", "quiz:real", "2"])
    assert [s[0] for s in sent] == ["buttons"] * 5 + ["text"]
    assert "question 1 of 5" in sent[0][1] and sent[0][2] == quizmod.BUTTONS
    assert "Reply 1 for real, 2 for fake" in sent[0][1]  # works without buttons too
    assert re.search(r"You got \d of 5", sent[-1][1]) and "Under 18?" in sent[-1][1]
    assert "💡 Habit:" in sent[1][1]


def test_quiz_in_pidgin(tmp_path):
    bot = make_bot(tmp_path)
    bot.handle(msg("pidgin", 0))
    bot.handle(msg("quiz", 1))
    assert "Spot di fake" in bot.sender.sent[-1][1] and "E real or e fake?" in bot.sender.sent[-1][1]


def test_whatsapp_button_reply_is_parsed():
    body = {"entry": [{"changes": [{"value": {"messages": [{
        "from": "2348011112222", "id": "wamid.B", "type": "interactive",
        "interactive": {"type": "button_reply", "button_reply": {"id": "quiz:fake", "title": "2 Fake"}}}]}}]}]}
    (m,) = parse_messages(body)
    assert m.kind == "interactive" and m.text == "quiz:fake" and quizmod.parse_answer(m.text) == "fake"


def test_any_other_message_ends_the_round_and_is_checked(tmp_path):
    bot = make_bot(tmp_path)
    bot.handle(msg("quiz", 0))
    bot.handle(msg("Pay N2,000 for your PVC at http://pvc-fee.example now", 1))
    last = bot.sender.sent[-1]
    assert last[0] == "text" and "question 2" not in last[1]
    assert any(word in last[1] for word in ("DANGEROUS", "SUSPICIOUS"))  # checked like any message
    assert bot.store.quiz_get(bot.who(msg("x"))) is None


def test_only_counts_and_one_24_hour_row_are_kept(tmp_path):
    bot = make_bot(tmp_path)
    sender = "2348099998888"
    bot.handle(msg("quiz voter", 0, sender=sender))
    bot.handle(msg("2", 1, sender=sender))
    raw = (tmp_path / "bot.db").read_bytes()
    assert sender.encode() not in raw
    with sqlite3.connect(tmp_path / "bot.db") as conn:
        (row,) = conn.execute("SELECT sender_hash, audience, position, score FROM bot_quiz").fetchall()
        counts = conn.execute("SELECT kind, key, count FROM bot_quiz_counts").fetchall()
    assert row[0] == bot.who(msg("x", sender=sender)) and row[1:3] == ("voter", 1)
    assert ("started", "voter", 1) in counts and any(k == "answered" for k, _, _ in counts)
    # The row goes after 24 hours even if the round is never finished...
    import time

    bot.store.expire(now=time.time() + 25 * 3600)
    with sqlite3.connect(tmp_path / "bot.db") as conn:
        assert conn.execute("SELECT COUNT(*) FROM bot_quiz").fetchone()[0] == 0
    # ...and at once when it is.
    play(bot, ["1", "2", "1", "2", "1"], start="quiz")
    with sqlite3.connect(tmp_path / "bot.db") as conn:
        assert conn.execute("SELECT COUNT(*) FROM bot_quiz").fetchone()[0] == 0
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"bot_quiz", "bot_quiz_counts"} <= tables
    scenario = LESSONS[0].text("scenario", "en").encode()
    assert scenario not in (tmp_path / "bot.db").read_bytes()


def test_results_file_hides_small_counts(tmp_path):
    bot = make_bot(tmp_path)
    for i in range(12):
        bot.store.quiz_count("answered", "v1")
    for i in range(7):
        bot.store.quiz_count("correct", "v1")
    for i in range(9):
        bot.store.quiz_count("answered", "v2")
    rows = quizmod.publishable(bot.store.quiz_counts())
    assert {"lesson_id": "v1", "answered": 12, "percent_right": 60} in rows
    assert {"lesson_id": "v2", "answered": None, "percent_right": None} in rows
    bot.write_trainer_results()
    assert quizmod.read(trainer_path(bot.config.db)) == rows
    # Re-checked when read back, even if the file were edited.
    trainer_path(bot.config.db).write_text(json.dumps({"rows": [
        {"lesson_id": "v1", "answered": 3, "percent_right": 33}, {"lesson_id": "zz9", "answered": 50, "percent_right": 50}]}))
    assert quizmod.read(trainer_path(bot.config.db)) == [{"lesson_id": "v1", "answered": None, "percent_right": None}]


def test_finished_round_writes_the_results_file(tmp_path):
    bot = make_bot(tmp_path)
    play(bot, ["1", "2", "1", "2", "1"])
    assert trainer_path(bot.config.db).is_file()


def test_sync_publishes_the_results_file_only(tmp_path, monkeypatch):
    from shineeye_hunter import sync_cli
    from shineeye_hunter.cli import main
    from shineeye_hunter.db import HitStore
    from shineeye_hunter.scorer import score_domain

    sys.path.insert(0, str(Path(__file__).parent))
    from test_sync import KEY, FakeSupabase

    db = tmp_path / "hits.db"
    HitStore(db).save(score_domain("inec-pvc-portal.xyz"))
    bot_dir = tmp_path / "bot"
    bot_dir.mkdir()
    (bot_dir / "shineeye_bot.db").write_bytes(b"not a database: the sync must not open it")
    from shineeye_hunter.bot import trends

    trends.write_atomically(bot_dir / "trainer.json", [{"lesson_id": "p1", "answered": 40, "percent_right": 70},
                                                      {"lesson_id": "p2", "answered": None, "percent_right": None}])
    fake = FakeSupabase()
    monkeypatch.setattr(sync_cli, "make_client", lambda url, key: fake.client())
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", KEY)
    monkeypatch.setenv("SHINEEYE_BOT_DB", str(bot_dir / "shineeye_bot.db"))
    assert main(["sync", "--db", str(db), "--no-files"]) == 0
    sent = sorted(fake.tables["trainer_results"].values(), key=lambda r: r["lesson_id"])
    assert sent == [{"lesson_id": "p1", "answered": 40, "percent_right": 70},
                    {"lesson_id": "p2", "answered": None, "percent_right": None}]


def test_quiz_on_telegram_uses_a_keyboard(tmp_path):
    pytest.importorskip("httpx")
    sys.path.insert(0, str(Path(__file__).parent))
    from test_telegram import FakeTelegramAPI, TOKEN

    from shineeye_hunter.bot import telegram as tg

    api = FakeTelegramAPI()
    config = BotConfig(db=str(tmp_path / "bot.db"), hash_salt=b"salt", scan=False, reply_mode="text",
                       statements=False, telegram_token=TOKEN, telegram_secret="x" * 20)
    bot = Bot(config, telegram=tg.TelegramClient(TOKEN, http=api))
    bot.handle(tg.parse_update({"update_id": 1, "message": {"message_id": 1, "chat": {"id": 5, "type": "private"},
                                                            "from": {"id": 5, "is_bot": False}, "text": "/quiz"}}))
    first = api.sent("sendMessage")[0]["json"]
    assert "question 1 of 5" in first["text"]
    assert first["reply_markup"]["keyboard"] == [[{"text": "1 Real"}, {"text": "2 Fake"}]]
    bot.handle(tg.parse_update({"update_id": 2, "message": {"message_id": 2, "chat": {"id": 5, "type": "private"},
                                                            "from": {"id": 5, "is_bot": False}, "text": "2 Fake"}}))
    assert "question 2 of 5" in api.sent("sendMessage")[1]["json"]["text"]


def test_simulate_plays_a_full_round(capsys):
    from shineeye_hunter.cli import main

    assert main(["bot", "--simulate", "quiz corps", "--answers", "1,2,1,2,1"]) == 0
    out = capsys.readouterr().out
    assert "question 5 of 5" in out and re.search(r"You got \d of 5", out)


def test_quiz_questions_are_voiced_only_from_recorded_clips(tmp_path):
    bot = make_bot(tmp_path)
    reply = bot.respond(msg("quiz", 0))
    assert reply.clips_only and reply.clips and reply.clips[0].startswith("trainer.")
    bot.config.reply_mode = "voice+text"

    class Voices:
        def can_speak(self, lang, clips):
            return True

        def recorded(self, lang, clips):
            return False

        def render(self, *a):
            raise AssertionError("must not use the speech model for a quiz question")

    bot.voices = Voices()
    assert bot.voice_note(reply) is None


# --- the kit ------------------------------------------------------------------------------------------

def test_kit_html_has_cards_answers_and_notices():
    html = trainer_cli.kit_html(LESSONS, "polling_staff", "pcm")
    assert html.count("class='card'") == 6
    assert "Under 18? Do this with a parent, guardian or teacher." in html
    assert "not INEC" in html and "Answers" in html
    assert "<script" not in html


def test_kit_pdf(tmp_path):
    pytest.importorskip("playwright")
    import os

    if not os.environ.get("SHINEEYE_CHROMIUM_PATH"):
        pytest.skip("needs Chromium (SHINEEYE_CHROMIUM_PATH)")
    out = tmp_path / "kit.pdf"
    assert trainer_cli.main(["kit", "--audience", "voter", "--out", str(out)]) == 0
    assert out.read_bytes().startswith(b"%PDF")
