"""Voice-note replies with a fake speech engine. No model download, no network."""

import shutil

import pytest

pytest.importorskip("yaml")

from shineeye_hunter.bot.config import BotConfig
from shineeye_hunter.bot.service import Bot
from shineeye_hunter.bot.translations import VOICE_REQUIRED, Translations
from shineeye_hunter.bot.voice import VoiceNotes, encode_ogg_opus, fit_to_vocab, sentences, speakable
from shineeye_hunter.bot.whatsapp import IncomingMessage, WhatsAppClient

SCAM = "Forward this to 10 groups or your PVC will be cancelled"


class FakeEngine:
    def __init__(self, fail=False):
        self.calls = []
        self.fail = fail

    def synthesize(self, text, model_id):
        if self.fail:
            raise RuntimeError("model crashed")
        self.calls.append((model_id, text))
        return [0.0] * 160, 16000


def fake_encode(samples, rate):
    return b"OggS" + bytes(len(samples) % 256 for _ in range(4))


class FakeSender:
    def __init__(self, voice_fails=False):
        self.sent = []
        self.voice_fails = voice_fails

    def send_text(self, to, body, reply_to=None):
        self.sent.append(("text", to, body, reply_to))

    def send_voice(self, to, audio, reply_to=None):
        if self.voice_fails:
            raise RuntimeError("upload failed")
        self.sent.append(("voice", to, audio, reply_to))


def make_bot(tmp_path, mode="voice+text", engine=None, sender=None):
    translations = Translations()
    voices = VoiceNotes({c: translations.voice(c) for c in translations.languages},
                        engine=engine or FakeEngine(), encode=fake_encode)
    config = BotConfig(db=str(tmp_path / "bot.db"), hash_salt=b"s", scan=False, reply_mode=mode)
    return Bot(config, translations=translations, sender=sender or FakeSender(), voices=voices)


def test_speakable_drops_markup_and_reads_domains():
    text = "*🛑 DANGEROUS: likely scam*\n• inec-pvc[.]xyz asks for your BVN.\n💡 Type inecnigeria.org yourself\n_ShineEye can make mistakes._"
    assert speakable(text) == ("DANGEROUS: likely scam. inec-pvc dot xyz asks for your B V N. "
                               "Type inecnigeria dot org yourself. ShineEye can make mistakes.")
    assert "INEC" in speakable("INEC never asks you to pay")


def test_speech_has_no_english_backup_line():
    t = Translations()
    reasons = [("payment", {})]
    assert "DANGEROUS" not in t.speech("ff", "DANGEROUS", reasons)
    assert "(" in t.reply("ff", "DANGEROUS", reasons)  # the text still carries it
    assert t.speech("en", "DANGEROUS", reasons).startswith("DANGEROUS: likely scam. It asks for money.")


def test_sentences():
    assert sentences("One. Two? Three!") == ["One.", "Two?", "Three!"]


def test_voices_set_only_for_checked_languages():
    t = Translations()
    voiced = {c for c in t.languages if t.voice(c)}
    assert voiced == {"en", "pcm", "ha", "yo", "ig"} == set(VOICE_REQUIRED)
    # A voice note can't show the English backup, so unreviewed languages stay text-only.
    assert not any(t.voice(c) for c in t.languages if t.about(c).get("english_backup"))


def test_verdict_goes_out_as_voice_note_then_text(tmp_path):
    bot = make_bot(tmp_path)
    bot.handle(IncomingMessage("wamid.1", "2348011112222", "text", SCAM))
    kinds = [s[0] for s in bot.sender.sent]
    assert kinds == ["voice", "text"]
    _, to, audio, reply_to = bot.sender.sent[0]
    assert to == "2348011112222" and reply_to == "wamid.1" and audio.startswith(b"OggS")
    model, said = bot.voices.engine.calls[0]
    assert model == "facebook/mms-tts-eng" and said.startswith("DANGEROUS: likely scam.")


def test_hausa_reply_uses_hausa_voice(tmp_path):
    bot = make_bot(tmp_path)
    bot.handle(IncomingMessage("w", "234", "text", "Don Allah a biya kudin rajista N1500 don katin zabe"))
    assert bot.voices.engine.calls[0][0] == "facebook/mms-tts-hau"


def test_igbo_reply_uses_igbo_voice(tmp_path):
    bot = make_bot(tmp_path)
    bot.handle(IncomingMessage("w", "234", "text", "Biko kwụọ ego maka kaadị ntuli aka gị ma zigara ndị otu iri"))
    assert [s[0] for s in bot.sender.sent] == ["voice", "text"]
    model, said = bot.voices.engine.calls[0]
    assert model == "facebook/mms-tts-ibo" and said.startswith("IHE EGWU")


def test_igbo_picked_by_name_gets_voice(tmp_path):
    bot = make_bot(tmp_path)
    bot.handle(IncomingMessage("w1", "234", "text", "Igbo"))
    bot.handle(IncomingMessage("w2", "234", "text", SCAM))
    assert [s[0] for s in bot.sender.sent] == ["voice", "text", "voice", "text"]
    assert {m for m, _ in bot.voices.engine.calls} == {"facebook/mms-tts-ibo"}


def test_missing_core_voice_is_a_translation_problem(tmp_path):
    t = Translations()
    t.data["ig"]["about"]["voice"] = ""
    assert "ig: missing about.voice (voice notes are required for this language)" in t.problems()
    assert Translations().problems() == []


@pytest.mark.parametrize("vocab, expected, skipped", [
    (set("abcdefghijklmnopqrstuvwxyz") | {"ọ", "ụ", "ị"}, "ọ dị mma", 0),            # precomposed letters
    (set("abcdefghijklmnopqrstuvwxyz") | {"\u0323"}, "o\u0323 di\u0323 mma", 0),    # letter + combining dot
    (set("abcdefghijklmnopqrstuvwxyz"), "o di mma", 0),                             # bare letters beat dropping the vowel
    (set("abcd"), "ọ dị mma", 4),                                                    # m and the vowels are missing
])
def test_fit_to_vocab_keeps_igbo_vowels(vocab, expected, skipped):
    assert fit_to_vocab("ọ dị mma", vocab) == (expected, skipped)


def test_voice_only_mode(tmp_path):
    bot = make_bot(tmp_path, mode="voice")
    bot.handle(IncomingMessage("w", "234", "text", SCAM))
    assert [s[0] for s in bot.sender.sent] == ["voice"]


def test_text_mode_never_speaks(tmp_path):
    bot = make_bot(tmp_path, mode="text")
    bot.handle(IncomingMessage("w", "234", "text", SCAM))
    assert [s[0] for s in bot.sender.sent] == ["text"] and bot.voices.engine.calls == []


def test_language_without_voice_gets_text(tmp_path):
    bot = make_bot(tmp_path, mode="voice")
    bot.handle(IncomingMessage("w1", "234", "text", "Efik"))
    bot.handle(IncomingMessage("w2", "234", "text", SCAM))
    assert [s[0] for s in bot.sender.sent] == ["text", "text"]


@pytest.mark.parametrize("engine, sender", [(FakeEngine(fail=True), FakeSender()),
                                            (FakeEngine(), FakeSender(voice_fails=True))])
def test_voice_failure_falls_back_to_text(tmp_path, caplog, engine, sender):
    bot = make_bot(tmp_path, mode="voice", engine=engine, sender=sender)
    bot.handle(IncomingMessage("w", "2348055554444", "text", SCAM))
    assert [s[0] for s in sender.sent] == ["text"]
    assert "RuntimeError" in caplog.text and "2348055554444" not in caplog.text


def test_short_messages_are_spoken_too(tmp_path):
    bot = make_bot(tmp_path)
    bot.handle(IncomingMessage("w", "234", "audio", ""))
    assert [s[0] for s in bot.sender.sent] == ["voice", "text"]
    assert bot.voices.engine.calls[0][1].startswith("I can check text messages and links.")


def test_repeated_reply_is_cached(tmp_path):
    bot = make_bot(tmp_path)
    for i in range(3):
        bot.handle(IncomingMessage(f"w{i}", f"23480{i}", "text", SCAM))
    assert len(bot.voices.engine.calls) == 1


def test_missing_voice_packages_means_text_only(tmp_path, monkeypatch):
    import shineeye_hunter.bot.voice as voice

    def no_torch(*a, **k):
        raise ImportError("no torch", name="torch")

    monkeypatch.setattr(voice, "MMSEngine", no_torch)
    # An empty voices folder: otherwise the recorded English clips make a voice note without torch
    # whenever ffmpeg is installed, and the test depended on the machine.
    empty = tmp_path / "voices"
    empty.mkdir()
    monkeypatch.setenv("SHINEEYE_VOICES_DIR", str(empty))
    sender = FakeSender()
    config = BotConfig(db=str(tmp_path / "bot.db"), hash_salt=b"s", scan=False)
    bot = Bot(config, sender=sender)
    bot.handle(IncomingMessage("w", "234", "text", SCAM))
    assert [s[0] for s in sender.sent] == ["text"]


def test_config_reply_mode(monkeypatch):
    monkeypatch.delenv("SHINEEYE_BOT_REPLY", raising=False)
    assert BotConfig.from_env().reply_mode == "voice+text" == BotConfig().reply_mode  # voice is core
    monkeypatch.setenv("SHINEEYE_BOT_REPLY", "voice")
    assert BotConfig.from_env().reply_mode == "voice"
    monkeypatch.setenv("SHINEEYE_BOT_REPLY", "loud")
    assert BotConfig.from_env().reply_mode == "voice+text"


def test_whatsapp_client_uploads_then_sends_voice_note():
    class FakeHTTP:
        def __init__(self):
            self.calls = []

        def post(self, url, json=None, headers=None, data=None, files=None):
            self.calls.append({"url": url, "json": json, "data": data, "files": files, "headers": headers})

            class R:
                def raise_for_status(self):
                    pass

                def json(self):
                    return {"id": "MEDIA42"}

            return R()

    http = FakeHTTP()
    WhatsAppClient("TOKEN", "123456", "v21.0", http=http).send_voice("234801", b"OggS...", reply_to="wamid.Z")
    upload, message = http.calls
    assert upload["url"] == "https://graph.facebook.com/v21.0/123456/media"
    assert upload["data"] == {"messaging_product": "whatsapp", "type": "audio/ogg"}
    assert upload["files"]["file"] == ("shineeye-reply.ogg", b"OggS...", "audio/ogg")
    assert message["url"] == "https://graph.facebook.com/v21.0/123456/messages"
    assert message["json"]["type"] == "audio"
    assert message["json"]["audio"] == {"id": "MEDIA42", "voice": True}
    assert message["json"]["context"] == {"message_id": "wamid.Z"}


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
def test_encode_ogg_opus_with_real_ffmpeg():
    np = pytest.importorskip("numpy")
    tone = 0.3 * np.sin(2 * np.pi * 440 * np.arange(16000) / 16000)
    audio = encode_ogg_opus(tone, 16000)
    assert audio.startswith(b"OggS") and b"OpusHead" in audio[:200]
    assert len(audio) < 512 * 1024
