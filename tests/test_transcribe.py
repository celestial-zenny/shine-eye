"""Voice notes: Azure AI Speech transcription and how the bot checks the words. No network."""

from __future__ import annotations

import json
import sqlite3

import pytest

pytest.importorskip("yaml")

from shineeye_hunter.bot.config import BotConfig
from shineeye_hunter.bot.service import Bot
from shineeye_hunter.bot.transcribe import MAX_AUDIO_BYTES, SpeechTranscriber, TranscriptionUnavailable
from shineeye_hunter.bot.whatsapp import IncomingMessage, parse_messages

ENDPOINT = "https://shineeye-speech.cognitiveservices.azure.com/"
KEY = "speech-key-not-real"
OGG = b"OggS" + b"\x00" * 60
SCAM = "Pay N2000 processing fee for your PVC at inec-pvc.xyz before Friday"


class Response:
    def __init__(self, status=200, body=None):
        self.status_code, self._body = status, body

    def json(self):
        if self._body is None:
            raise ValueError("no json")
        return self._body


class FakeHttp:
    def __init__(self, *answers):
        self.answers = list(answers)
        self.calls = []

    def post(self, url, headers=None, files=None, data=None):
        self.calls.append((url, headers, files, data))
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


def heard(*texts):
    return Response(200, {"combinedPhrases": [{"text": t} for t in texts]})


def transcriber(http):
    return SpeechTranscriber(ENDPOINT, KEY, http=http)


# --- the Azure client ---------------------------------------------------------------------

def test_sends_the_voice_note_as_is_and_joins_phrases():
    http = FakeHttp(heard(" Pay N2000 ", "for your PVC "))
    assert transcriber(http).transcribe(OGG, "audio/ogg; codecs=opus") == "Pay N2000 for your PVC"
    [(url, headers, files, data)] = http.calls
    assert url == ("https://shineeye-speech.cognitiveservices.azure.com/speechtotext/"
                   "transcriptions:transcribe?api-version=2025-10-15")
    assert headers == {"Ocp-Apim-Subscription-Key": KEY}
    assert files["audio"][1:] == (OGG, "audio/ogg")
    assert json.loads(data["definition"]) == {"enhancedMode": {"enabled": True, "task": "transcribe"}}


@pytest.mark.parametrize("language, locale", [("ha", "ha-NG"), ("yo", "yo-NG"), ("ig", "ig-NG"), ("en", "en-NG")])
def test_picked_language_is_a_locale_hint(language, locale):
    http = FakeHttp(heard("x"))
    transcriber(http).transcribe(OGG, "audio/ogg", language)
    assert json.loads(http.calls[0][3]["definition"])["locales"] == [locale]


@pytest.mark.parametrize("language", ["pcm", "efi", "igl", None])
def test_languages_without_a_locale_are_auto_detected(language):
    http = FakeHttp(heard("x"))
    transcriber(http).transcribe(OGG, "audio/ogg", language)
    assert "locales" not in json.loads(http.calls[0][3]["definition"])


@pytest.mark.parametrize("data, mime, reason", [
    (OGG, "video/mp4", "not supported"),
    (b"", "audio/ogg", "empty"),
    (b"x" * (MAX_AUDIO_BYTES + 1), "audio/ogg", "too long"),
])
def test_refuses_before_sending_anything(data, mime, reason):
    http = FakeHttp()
    with pytest.raises(TranscriptionUnavailable, match=reason):
        transcriber(http).transcribe(data, mime)
    assert http.calls == []


def test_errors_are_reported_without_content():
    with pytest.raises(TranscriptionUnavailable, match="HTTP 401"):
        transcriber(FakeHttp(Response(401))).transcribe(OGG, "audio/ogg")
    with pytest.raises(TranscriptionUnavailable, match="ConnectionError"):
        transcriber(FakeHttp(ConnectionError("down"))).transcribe(OGG, "audio/ogg")
    with pytest.raises(TranscriptionUnavailable, match="not JSON"):
        transcriber(FakeHttp(Response(200))).transcribe(OGG, "audio/ogg")
    with pytest.raises(ValueError):
        SpeechTranscriber("http://plain.example/", KEY)
    assert KEY not in repr(transcriber(FakeHttp()))


# --- WhatsApp payload ---------------------------------------------------------------------

def test_parse_voice_note_keeps_media_id():
    payload = {"entry": [{"changes": [{"value": {"messages": [
        {"id": "wamid.7", "from": "2348099988877", "type": "audio",
         "audio": {"id": "987654321", "mime_type": "audio/ogg; codecs=opus", "voice": True}},
    ]}}]}]}
    [msg] = parse_messages(payload)
    assert (msg.kind, msg.text, msg.media_id, msg.mime_type) == ("audio", "", "987654321", "audio/ogg; codecs=opus")


# --- the bot ------------------------------------------------------------------------------

class FakeSender:
    def __init__(self, error=None):
        self.error, self.downloads = error, []

    def download_media(self, media_id, max_bytes):
        self.downloads.append((media_id, max_bytes))
        if self.error:
            raise self.error
        return OGG, "audio/ogg"


class FakeTranscriber:
    def __init__(self, text="", error=None):
        self.text, self.error, self.seen = text, error, []

    def transcribe(self, data, mime, language=None):
        self.seen.append((data, mime, language))
        if self.error:
            raise self.error
        return self.text


def make_bot(tmp_path, transcriber_=None, sender=None, **config):
    cfg = BotConfig(db=str(tmp_path / "bot.db"), hash_salt=b"s", scan=False, reply_mode="text", **config)
    return Bot(cfg, sender=sender or FakeSender(), transcriber=transcriber_)


def voice(media_id="987654321"):
    return IncomingMessage("wamid.7", "2348099988877", "audio", "", media_id, "audio/ogg; codecs=opus")


def test_voice_note_scam_is_dangerous_and_shows_what_was_heard(tmp_path):
    t, sender = FakeTranscriber(SCAM), FakeSender()
    reply = make_bot(tmp_path, t, sender).reply_to(voice())
    first, rest = reply.split("\n\n", 1)
    assert first == "🎙️ “Pay N2000 processing fee for your PVC at inec-pvc[.]xyz before Friday”"
    assert rest.startswith("*🛑 DANGEROUS")
    assert sender.downloads == [("987654321", MAX_AUDIO_BYTES)]
    assert t.seen == [(OGG, "audio/ogg", None)]


def test_voice_reply_speaks_the_verdict_not_the_transcript(tmp_path):
    reply = make_bot(tmp_path, FakeTranscriber(SCAM)).respond(voice())
    assert "inec-pvc" in reply.text and "processing fee for your PVC at" not in reply.speech


def test_picked_language_is_passed_as_a_hint(tmp_path):
    t = FakeTranscriber("Ku biya naira dubu biyu domin PVC")
    bot = make_bot(tmp_path, t)
    bot.reply_to(IncomingMessage("wamid.1", "2348099988877", "text", "Hausa"))
    bot.reply_to(voice())
    assert t.seen[-1][2] == "ha"


def test_long_transcripts_are_cut_in_the_reply(tmp_path):
    reply = make_bot(tmp_path, FakeTranscriber("pay now " * 100)).reply_to(voice())
    assert len(reply.split("\n\n", 1)[0]) < 320 and "…”" in reply


@pytest.mark.parametrize("t, sender", [
    (FakeTranscriber(""), FakeSender()),                                                  # silence
    (FakeTranscriber(error=TranscriptionUnavailable("HTTP 500")), FakeSender()),          # Azure failed
    (FakeTranscriber(SCAM), FakeSender(error=RuntimeError("HTTP 404"))),                  # download failed
    (None, FakeSender()),                                                                 # not configured
])
def test_unusable_voice_note_asks_for_text(tmp_path, t, sender):
    bot = make_bot(tmp_path, t, sender)
    assert bot.reply_to(voice()) == bot.translations.message("en", "unsupported")


def test_voice_notes_are_never_stored_or_logged(tmp_path, caplog):
    caplog.set_level("DEBUG")
    secret = "Ada Obi, pay N2000 processing fee for your PVC to 0123456789"
    make_bot(tmp_path, FakeTranscriber(secret)).reply_to(voice())
    make_bot(tmp_path, FakeTranscriber(error=TranscriptionUnavailable("HTTP 500"))).reply_to(voice())
    dump = "\n".join(sqlite3.connect(tmp_path / "bot.db").iterdump())
    for leaked in ("Ada Obi", "0123456789", "2348099988877", "987654321"):
        assert leaked not in dump and leaked not in caplog.text
    assert "voice note not transcribed: HTTP 500" in caplog.text


def test_speech_settings_come_from_the_environment(monkeypatch):
    monkeypatch.setenv("AZURE_SPEECH_ENDPOINT", ENDPOINT)
    monkeypatch.setenv("AZURE_SPEECH_KEY", KEY)
    config = BotConfig.from_env()
    assert (config.speech_endpoint, config.speech_key) == (ENDPOINT, KEY)
    assert KEY not in repr(config) and "transcribe=True" in repr(config)
