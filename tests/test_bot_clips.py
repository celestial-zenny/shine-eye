"""Recorded human voice clips: script, lookup, stitching and fallback. No model, no network."""

import shutil
import subprocess

import pytest

pytest.importorskip("yaml")

from shineeye_hunter.bot.config import BotConfig
from shineeye_hunter.bot.service import Bot
from shineeye_hunter.bot.translations import Translations
from shineeye_hunter.bot.voice import ClipLibrary, VoiceNotes, clip_filename
from shineeye_hunter.bot.whatsapp import IncomingMessage
from shineeye_hunter.bot_cli import main as bot_main

SCAM = "Pay N2,000 make dem release your PVC. Share to 5 groups"
needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")


class FakeEngine:
    def __init__(self):
        self.calls = []

    def synthesize(self, text, model_id):
        self.calls.append(text)
        return [0.0] * 160, 16000


class FakeSender:
    def __init__(self):
        self.sent = []

    def send_text(self, to, body, reply_to=None):
        self.sent.append(("text", body))

    def send_voice(self, to, audio, reply_to=None):
        self.sent.append(("voice", audio))


class FakeLibrary(ClipLibrary):
    """Clips that exist only as names; stitching returns the IDs as bytes."""

    def __init__(self, tmp_path, recorded):
        super().__init__(tmp_path)
        self.recorded_ids = recorded

    def path(self, lang, clip_id):
        return self.root if (lang, clip_id) in self.recorded_ids else None

    def stitch(self, lang, clip_ids):
        return "|".join(clip_ids).encode()


def tone(path, seconds=1.0, volume=0.5):
    subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono:d=0.3",
                    "-f", "lavfi", "-i", f"sine=frequency=440:duration={seconds}", "-filter_complex",
                    f"[1]volume={volume}[t];[0][t][0]concat=n=3:v=0:a=1", "-y", str(path)], check=True)


def make_bot(tmp_path, library, engine=None):
    t = Translations()
    voices = VoiceNotes({c: t.voice(c) for c in t.languages}, engine=engine or FakeEngine(),
                        encode=lambda s, r: b"TTS", clips=library, encode_raw=lambda raw, rate: b"CLIPS:" + raw)
    config = BotConfig(db=str(tmp_path / "bot.db"), hash_salt=b"s", scan=False)
    return Bot(config, translations=t, sender=FakeSender(), voices=voices), voices


def test_clip_script_covers_every_fixed_sentence():
    t = Translations()
    rows = t.clip_script("en")
    ids = {r["clip_id"] for r in rows}
    assert {"verdict.DANGEROUS", "reasons.payment", "tips.DANGEROUS", "messages.footer"} <= ids
    assert "messages.language_menu" not in ids  # lists every language: stays text/model only
    assert all("{" not in r["text"] for r in rows)
    assert all(r["file"] == clip_filename(r["clip_id"]) for r in rows)
    assert not any(r["translate"] for r in rows)


def test_placeholder_sentences_use_the_generic_spoken_wording():
    t = Translations()
    en = {r["clip_id"]: r for r in t.clip_script("en")}
    assert en["reasons.lookalike_domain"]["text"] == "The link looks like INEC but is not an official INEC website."
    ha = {r["clip_id"]: r for r in t.clip_script("ha")}
    # No Hausa spoken wording yet: the speaker translates the English one.
    assert ha["reasons.lookalike_domain"]["translate"] is True
    assert ha["verdict.DANGEROUS"]["translate"] is False
    assert "ℹ" not in ha["verdict.NO_SIGNS"]["text"]


def test_reply_carries_clip_ids_in_spoken_order(tmp_path):
    bot, _ = make_bot(tmp_path, FakeLibrary(tmp_path, set()))
    reply = bot.respond(IncomingMessage(id="m1", sender="2348000000000", kind="text", text=SCAM))
    assert reply.clips[0] == "verdict.DANGEROUS"
    assert reply.clips[-2:] == ("tips.DANGEROUS", "messages.footer")
    assert len(reply.clips) == 5


def test_fully_recorded_reply_uses_clips_and_skips_the_model(tmp_path):
    t = Translations()
    ids = {(lang, r["clip_id"]) for lang in t.languages for r in t.clip_script(lang)}
    engine = FakeEngine()
    bot, _ = make_bot(tmp_path, FakeLibrary(tmp_path, ids), engine)
    bot.handle(IncomingMessage(id="m1", sender="2348000000000", kind="text", text=SCAM))
    kinds = [kind for kind, _ in bot.sender.sent]
    assert kinds == ["voice", "text"]
    assert bot.sender.sent[0][1].startswith(b"CLIPS:verdict.DANGEROUS|")
    assert engine.calls == []


def test_missing_clip_falls_back_to_the_model_voice(tmp_path):
    t = Translations()
    ids = {(lang, r["clip_id"]) for lang in t.languages for r in t.clip_script(lang)
           if r["clip_id"] != "messages.footer"}
    engine = FakeEngine()
    bot, _ = make_bot(tmp_path, FakeLibrary(tmp_path, ids), engine)
    bot.handle(IncomingMessage(id="m1", sender="2348000000000", kind="text", text=SCAM))
    assert bot.sender.sent[0] == ("voice", b"TTS")
    assert len(engine.calls) == 1


def test_clips_work_without_any_model(tmp_path):
    t = Translations()
    library = FakeLibrary(tmp_path, {("ha", r["clip_id"]) for r in t.clip_script("ha")})
    voices = VoiceNotes({}, engine=None, clips=library, encode_raw=lambda raw, rate: raw)
    voices._engine_failed = True  # as if torch/transformers were not installed
    clips = t.speech_clips("DANGEROUS", [("payment", {})])
    assert voices.can_speak("ha", clips)
    assert voices.render("ignored", "ha", clips) == b"verdict.DANGEROUS|reasons.payment|tips.DANGEROUS|messages.footer"
    assert not voices.can_speak("ha", ())


@needs_ffmpeg
def test_real_clips_are_stitched_into_one_opus_voice_note(tmp_path):
    (tmp_path / "en").mkdir()
    for name in ("verdict_DANGEROUS.m4a", "reasons_payment.wav", "tips_DANGEROUS.ogg", "messages_footer.mp3"):
        tone(tmp_path / "en" / name)
    library = ClipLibrary(tmp_path)
    voices = VoiceNotes({}, clips=library)
    clips = ("verdict.DANGEROUS", "reasons.payment", "tips.DANGEROUS", "messages.footer")
    audio = voices.render("", "en", clips)
    assert audio[:4] == b"OggS"
    out = tmp_path / "out.ogg"
    out.write_bytes(audio)
    probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_name,channels",
                            "-of", "default=nw=1", str(out)], capture_output=True, text=True, check=True).stdout
    assert "codec_name=opus" in probe and "channels=1" in probe
    duration = float(probe.split("duration=")[1].split()[0])
    # 4 clips of ~1 s (leading/trailing silence trimmed) plus 3 short pauses.
    assert 4.0 < duration < 6.5
    assert voices.render("", "en", clips) is audio  # cached


@needs_ffmpeg
def test_clips_check_flags_quiet_and_unknown_files(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("COLUMNS", "250")  # keep table cells on one line
    (tmp_path / "en").mkdir()
    tone(tmp_path / "en" / "verdict_SAFE.wav")
    tone(tmp_path / "en" / "verdict_DANGEROUS.wav", volume=0.01)
    tone(tmp_path / "en" / "hello.wav")
    assert bot_main(["--clips-check", "--voices", str(tmp_path)]) == 1
    out = capsys.readouterr().out
    assert f"2/{len(Translations().clip_script('en'))}" in out
    assert "too quiet" in out
    assert "unknown file name" in out


def test_clips_script_writes_markdown_and_csv(tmp_path):
    assert bot_main(["--clips-script", "yo", "--out", str(tmp_path)]) == 0
    md = (tmp_path / "yo.md").read_text(encoding="utf-8")
    assert "verdict_DANGEROUS" in md and "How to record" in md
    lines = (tmp_path / "yo.csv").read_text(encoding="utf-8").splitlines()
    assert lines[0] == "file,clip_id,text,translate"
    assert len(lines) == 1 + len(Translations().clip_script("yo"))
    assert bot_main(["--clips-script", "xx", "--out", str(tmp_path)]) == 2
