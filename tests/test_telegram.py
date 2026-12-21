"""Telegram channel with a fake Bot API. No network calls."""

import json
import sqlite3

import pytest

pytest.importorskip("yaml")
pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient

from shineeye_hunter import bot_cli
from shineeye_hunter.bot import telegram as tg
from shineeye_hunter.bot.app import create_app
from shineeye_hunter.bot.config import BotConfig
from shineeye_hunter.bot.service import Bot
from shineeye_hunter.bot.translations import Translations
from shineeye_hunter.bot.voice import VoiceNotes

SECRET = "tg-secret-0123456789abcdef"
TOKEN = "123456789:AAFakeFakeFakeFakeFakeFakeFakeFake12"
CHAT = 987654321
SCAM = "URGENT: INEC is linking voter cards to bank accounts. Reply with your BVN and ATM PIN to keep your card active."


class FakeEngine:
    def synthesize(self, text, model_id):
        return [0.0] * 160, 16000


class FakeResponse:
    def __init__(self, body=None, content=b"", status=200, headers=None):
        self._body, self.content, self.status_code, self.headers = body, content, status, headers or {}

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")

    def json(self):
        return self._body


class FakeTelegramAPI:
    """Records every call; answers like the Bot API."""

    def __init__(self):
        self.calls = []

    def post(self, url, json=None, data=None, files=None):
        method = url.rsplit("/", 1)[1]
        self.calls.append({"url": url, "method": method, "json": json, "data": data, "files": files})
        if method == "getFile":
            return FakeResponse({"ok": True, "result": {"file_path": "voice/file_1.oga", "file_size": 2000}})
        if method == "getMe":
            return FakeResponse({"ok": True, "result": {"username": "ShineEyeTestBot"}})
        return FakeResponse({"ok": True, "result": True})

    def get(self, url):
        self.calls.append({"url": url, "method": "GET"})
        return FakeResponse(content=b"OggS-voice", headers={"content-type": "audio/ogg"})

    def sent(self, method):
        return [c for c in self.calls if c["method"] == method]


def update(text=None, update_id=1, chat_type="private", **extra):
    msg = {"message_id": 10, "date": 1760000000,
           "chat": {"id": CHAT, "type": chat_type, "first_name": "Test", "username": "someone_test"},
           "from": {"id": CHAT, "is_bot": False, "first_name": "Test", "username": "someone_test"}}
    if text is not None:
        msg["text"] = text
    msg.update(extra)
    return {"update_id": update_id, "message": msg}


def make(tmp_path, mode="voice+text", secret=SECRET):
    api = FakeTelegramAPI()
    translations = Translations()
    voices = VoiceNotes({c: translations.voice(c) for c in translations.languages}, engine=FakeEngine(),
                       encode=lambda samples, rate: b"OggS-reply")
    config = BotConfig(app_secret="wa", hash_salt=b"salt", db=str(tmp_path / "bot.db"), scan=False,
                       reply_mode=mode, telegram_token=TOKEN, telegram_secret=secret)
    bot = Bot(config, translations=translations, voices=voices, telegram=tg.TelegramClient(TOKEN, http=api))
    return TestClient(create_app(config, bot)), api, bot


def post(client, body, secret=SECRET):
    headers = {"Content-Type": "application/json"}
    if secret is not None:
        headers["X-Telegram-Bot-Api-Secret-Token"] = secret
    return client.post("/telegram", content=json.dumps(body).encode(), headers=headers)


def test_bad_or_missing_secret_gets_401(tmp_path):
    client, api, _ = make(tmp_path)
    assert post(client, update("hi"), secret="wrong-secret-0123456789").status_code == 401
    assert post(client, update("hi"), secret=None).status_code == 401
    assert api.calls == []


def test_no_secret_configured_refuses_everything(tmp_path):
    client, api, _ = make(tmp_path, secret="")
    assert post(client, update("hi"), secret="").status_code == 401
    assert post(client, update("hi")).status_code == 401
    assert api.calls == []


def test_secret_is_compared_in_constant_time(monkeypatch):
    seen = []
    real = tg.hmac.compare_digest
    monkeypatch.setattr(tg.hmac, "compare_digest", lambda a, b: seen.append(1) or real(a, b))
    assert tg.check_secret(SECRET, SECRET) and not tg.check_secret(SECRET, "x" * 20)
    assert len(seen) == 2


def test_forwarded_scam_gets_voice_and_text(tmp_path):
    client, api, bot = make(tmp_path)
    body = update(SCAM, forward_origin={"type": "hidden_user", "sender_user_name": "Somebody", "date": 1})
    response = post(client, body)
    assert response.status_code == 200 and response.json()["queued"] == 1
    voice, text = api.sent("sendVoice"), api.sent("sendMessage")
    assert len(voice) == 1 and voice[0]["data"]["chat_id"] == str(CHAT)
    assert voice[0]["files"]["voice"][1] == b"OggS-reply"
    assert len(text) == 1 and "SUSPICIOUS" in text[0]["json"]["text"]
    assert text[0]["json"]["link_preview_options"] == {"is_disabled": True}
    calls = [c["method"] for c in api.calls]
    assert calls.index("sendVoice") < calls.index("sendMessage")  # voice first, like WhatsApp


def test_text_only_mode_sends_no_voice(tmp_path):
    client, api, _ = make(tmp_path, mode="text")
    post(client, update(SCAM))
    assert api.sent("sendVoice") == [] and len(api.sent("sendMessage")) == 1


def test_start_gives_privacy_and_age_notice(tmp_path):
    client, api, _ = make(tmp_path)
    post(client, update("/start"))
    body = api.sent("sendMessage")[0]["json"]["text"]
    assert "Under 18? Do this with a parent, guardian or teacher." in body
    assert "Team ShineEye" in body and "not INEC" in body and "/stop" in body


def test_stop_forgets_language_choice(tmp_path):
    client, api, bot = make(tmp_path)
    post(client, update("pidgin", update_id=1))
    who = bot.who(tg.parse_update(update("x")))
    assert bot.store.get_language(who) == "pcm"
    post(client, update("/stop@ShineEyeTestBot", update_id=2))
    assert bot.store.get_language(who) is None
    assert "forget" in api.sent("sendMessage")[-1]["json"]["text"].lower() or "E don do" in api.sent("sendMessage")[-1]["json"]["text"]


def test_quiz_command_is_not_checked_as_a_message(tmp_path):
    client, api, _ = make(tmp_path)
    post(client, update("/quiz"))
    body = api.sent("sendMessage")[0]["json"]["text"]
    assert "DANGEROUS" not in body and "NO SIGNS" not in body.upper()


def test_groups_bots_and_edits_are_ignored(tmp_path):
    client, api, _ = make(tmp_path)
    assert post(client, update(SCAM, chat_type="group")).json()["queued"] == 0
    bot_msg = update(SCAM, update_id=2)
    bot_msg["message"]["from"]["is_bot"] = True
    assert post(client, bot_msg).json()["queued"] == 0
    assert post(client, {"update_id": 3, "edited_message": update(SCAM)["message"]}).json()["queued"] == 0
    assert api.calls == []


def test_redelivered_update_answered_once(tmp_path):
    client, api, _ = make(tmp_path)
    post(client, update(SCAM, update_id=7))
    post(client, update(SCAM, update_id=7))
    assert len(api.sent("sendMessage")) == 1


def test_rate_limit_applies_on_telegram(tmp_path):
    client, api, bot = make(tmp_path, mode="text")
    bot.limiter.limit = 2
    for i in range(3):
        post(client, update(SCAM, update_id=100 + i))
    texts = [c["json"]["text"] for c in api.sent("sendMessage")]
    assert len(texts) == 3 and "try again in an hour" in texts[-1]


def test_nothing_personal_is_stored(tmp_path):
    client, api, bot = make(tmp_path)
    post(client, update(SCAM))
    post(client, update("pidgin", update_id=2))
    raw = b"".join(p.read_bytes() for p in tmp_path.iterdir() if p.is_file())
    for secret in (str(CHAT).encode(), b"someone_test", b"BVN and ATM PIN", b"Test"):
        assert secret not in raw
    # Telegram chats never share a hash with the same digits on WhatsApp.
    from shineeye_hunter.bot.whatsapp import IncomingMessage
    wa = IncomingMessage("w1", str(CHAT), "text", "x")
    assert bot.who(wa) != bot.who(tg.parse_update(update("x")))


def test_voice_note_is_downloaded_through_the_bot_api(tmp_path):
    client, api, bot = make(tmp_path)

    class Transcriber:
        def transcribe(self, data, mime_type, language):
            assert data == b"OggS-voice"
            return SCAM

    bot.transcriber = Transcriber()
    post(client, update(voice={"file_id": "AwACAgQAAxkBAAIBfakefileid", "mime_type": "audio/ogg", "file_size": 2000}))
    assert api.sent("getFile")[0]["json"] == {"file_id": "AwACAgQAAxkBAAIBfakefileid"}
    assert "SUSPICIOUS" in api.sent("sendMessage")[0]["json"]["text"]


def test_token_never_logged(tmp_path, caplog):
    caplog.set_level("DEBUG")
    client, api, _ = make(tmp_path)
    api.post = lambda *a, **k: FakeResponse(status=500)
    post(client, update(SCAM))
    assert TOKEN not in caplog.text and TOKEN.split(":")[1] not in caplog.text
    assert TOKEN not in repr(tg.TelegramClient(TOKEN, http=api)) and TOKEN not in repr(BotConfig(telegram_token=TOKEN))


@pytest.mark.parametrize("body", [{}, {"update_id": 1}, {"update_id": 1, "message": "x"}, [], None,
                                  {"update_id": 1, "message": {"chat": {"type": "private"}}}])
def test_parse_update_tolerates_odd_payloads(body):
    assert tg.parse_update(body) is None


def test_set_webhook_command(tmp_path, monkeypatch, capsys):
    api = FakeTelegramAPI()
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", TOKEN)
    monkeypatch.setenv("TELEGRAM_WEBHOOK_SECRET", SECRET)
    from rich.console import Console

    console = Console(force_terminal=False, width=200)
    assert bot_cli.set_telegram_webhook("https://bot.example/telegram", console, http=api) == 0
    hook = api.sent("setWebhook")[0]["json"]
    assert hook == {"url": "https://bot.example/telegram", "secret_token": SECRET, "allowed_updates": ["message"],
                    "drop_pending_updates": True, "max_connections": 20}
    out = capsys.readouterr().out
    assert "@ShineEyeTestBot" in out and TOKEN not in out and SECRET not in out
    assert bot_cli.set_telegram_webhook("http://bot.example/telegram", console, http=api) == 2
    assert bot_cli.set_telegram_webhook("https://bot.example/webhook", console, http=api) == 2
    monkeypatch.setenv("TELEGRAM_WEBHOOK_SECRET", "short")
    assert bot_cli.set_telegram_webhook("https://bot.example/telegram", console, http=api) == 2


def test_whatsapp_still_works_alongside(tmp_path):
    from shineeye_hunter.bot.whatsapp import sign

    client, api, bot = make(tmp_path, mode="text")

    class WA:
        sent = []

        def send_text(self, to, body, reply_to=None):
            self.sent.append(to)

    bot.sender = WA()
    raw = json.dumps({"entry": [{"changes": [{"value": {"messages": [
        {"from": "2348011112222", "id": "wamid.X", "type": "text", "text": {"body": SCAM}}]}}]}]}).encode()
    r = client.post("/webhook", content=raw, headers={"X-Hub-Signature-256": sign("wa", raw)})
    assert r.status_code == 200 and WA.sent == ["2348011112222"] and api.calls == []
