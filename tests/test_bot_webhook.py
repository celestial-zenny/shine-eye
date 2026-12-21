"""FastAPI webhook with mocked WhatsApp Cloud API payloads. No network calls."""

import json

import pytest

pytest.importorskip("yaml")
pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient

from shineeye_hunter.bot.app import create_app
from shineeye_hunter.bot.config import BotConfig
from shineeye_hunter.bot.service import Bot
from shineeye_hunter.bot.whatsapp import WhatsAppClient, parse_messages, sign, verify_signature

SECRET = "test-app-secret"
VERIFY = "test-verify-token"


class FakeSender:
    def __init__(self, fail=False):
        self.sent = []
        self.fail = fail

    def send_text(self, to, body, reply_to=None):
        if self.fail:
            raise RuntimeError("graph api down")
        self.sent.append({"to": to, "body": body, "reply_to": reply_to})


def payload(*messages, statuses=None):
    """A webhook body shaped like Meta's, one change holding ``messages``."""
    value = {
        "messaging_product": "whatsapp",
        "metadata": {"display_phone_number": "15550001111", "phone_number_id": "123"},
        "contacts": [{"profile": {"name": "Test User"}, "wa_id": "2348011112222"}],
    }
    if messages:
        value["messages"] = list(messages)
    if statuses:
        value["statuses"] = statuses
    return {"object": "whatsapp_business_account",
            "entry": [{"id": "WABA", "changes": [{"field": "messages", "value": value}]}]}


def text_message(body, msg_id="wamid.A1", sender="2348011112222"):
    return {"from": sender, "id": msg_id, "timestamp": "1760000000", "type": "text", "text": {"body": body}}


@pytest.fixture
def setup(tmp_path):
    config = BotConfig(verify_token=VERIFY, app_secret=SECRET, hash_salt=b"salt",
                       db=str(tmp_path / "bot.db"), scan=False)
    sender = FakeSender()
    bot = Bot(config, sender=sender)
    return TestClient(create_app(config, bot)), sender, bot


def post(client, body, secret=SECRET):
    raw = json.dumps(body).encode()
    headers = {"Content-Type": "application/json"}
    if secret:
        headers["X-Hub-Signature-256"] = sign(secret, raw)
    return client.post("/webhook", content=raw, headers=headers)


def test_verify_handshake(setup):
    client, _, _ = setup
    ok = client.get("/webhook", params={"hub.mode": "subscribe", "hub.verify_token": VERIFY, "hub.challenge": "1158201444"})
    assert ok.status_code == 200 and ok.text == "1158201444"
    bad = client.get("/webhook", params={"hub.mode": "subscribe", "hub.verify_token": "wrong", "hub.challenge": "x"})
    assert bad.status_code == 403


def test_verify_refuses_when_no_token_configured(tmp_path):
    config = BotConfig(app_secret=SECRET, hash_salt=b"s", db=str(tmp_path / "b.db"), scan=False)
    client = TestClient(create_app(config, Bot(config)))
    r = client.get("/webhook", params={"hub.mode": "subscribe", "hub.verify_token": "", "hub.challenge": "x"})
    assert r.status_code == 403


def test_text_message_gets_reply(setup):
    client, sender, _ = setup
    r = post(client, payload(text_message("Forward this to 10 groups or your PVC will be cancelled")))
    assert r.status_code == 200 and r.json() == {"status": "ok", "queued": 1, "busy": 0}
    assert len(sender.sent) == 1
    sent = sender.sent[0]
    assert sent["to"] == "2348011112222" and sent["reply_to"] == "wamid.A1"
    assert sent["body"].startswith("*🛑 DANGEROUS")


def test_reply_in_hausa(setup):
    client, sender, _ = setup
    post(client, payload(text_message("Don Allah a biya kudin rajista N1500 don katin zabe")))
    assert sender.sent[0]["body"].startswith("*🛑 HAƊARI")


def test_official_link_reply(setup):
    client, sender, _ = setup
    post(client, payload(text_message("is https://cvr.inecnigeria.org real?")))
    assert sender.sent[0]["body"].startswith("*✅ SAFE")


def test_bad_or_missing_signature_rejected(setup):
    client, sender, _ = setup
    assert post(client, payload(text_message("hi")), secret="wrong").status_code == 403
    assert post(client, payload(text_message("hi")), secret=None).status_code == 403
    assert sender.sent == []


def test_rejects_everything_without_app_secret(tmp_path):
    config = BotConfig(verify_token=VERIFY, hash_salt=b"s", db=str(tmp_path / "b.db"), scan=False)
    sender = FakeSender()
    client = TestClient(create_app(config, Bot(config, sender=sender)))
    assert post(client, payload(text_message("hi")), secret="").status_code == 403
    assert sender.sent == []


def test_invalid_json(setup):
    client, _, _ = setup
    raw = b"not json"
    r = client.post("/webhook", content=raw, headers={"X-Hub-Signature-256": sign(SECRET, raw)})
    assert r.status_code == 400


def test_redelivered_message_answered_once(setup):
    client, sender, _ = setup
    body = payload(text_message("Share this to 5 groups"))
    post(client, body)
    r = post(client, body)
    assert r.json()["queued"] == 0
    assert len(sender.sent) == 1


def test_status_updates_ignored(setup):
    client, sender, _ = setup
    r = post(client, payload(statuses=[{"id": "wamid.X", "status": "delivered", "recipient_id": "234"}]))
    assert r.status_code == 200 and r.json()["queued"] == 0
    assert sender.sent == []


def test_voice_note_gets_unsupported_reply(setup):
    client, sender, _ = setup
    post(client, payload({"from": "234", "id": "wamid.V", "type": "audio", "audio": {"id": "media1"}}))
    assert sender.sent[0]["body"].startswith("I can check text messages")


def test_image_caption_is_checked(setup):
    client, sender, _ = setup
    post(client, payload({"from": "234", "id": "wamid.I", "type": "image",
                          "image": {"id": "m", "caption": "gvly.xyz"}}))
    assert "DANGEROUS" in sender.sent[0]["body"]


def test_several_messages_in_one_delivery(setup):
    client, sender, _ = setup
    r = post(client, payload(text_message("hello", "w1", "111"), text_message("gvly.xyz", "w2", "222")))
    assert r.json()["queued"] == 2
    assert [s["to"] for s in sender.sent] == ["111", "222"]


def test_send_failure_does_not_break_webhook(tmp_path, caplog):
    config = BotConfig(verify_token=VERIFY, app_secret=SECRET, hash_salt=b"s", db=str(tmp_path / "b.db"), scan=False)
    client = TestClient(create_app(config, Bot(config, sender=FakeSender(fail=True))))
    r = post(client, payload(text_message("Pay N2000 for PVC", sender="2348055554444")))
    assert r.status_code == 200
    assert "RuntimeError" in caplog.text and "2348055554444" not in caplog.text


def test_health(setup):
    client, _, _ = setup
    assert client.get("/health").json() == {"status": "ok"}


@pytest.mark.parametrize("body", [{}, {"entry": None}, {"entry": [{"changes": [{"value": {"messages": [{}]}}]}]}, []])
def test_parse_messages_tolerates_odd_payloads(body):
    assert parse_messages(body) == []


def test_message_repr_hides_sender_and_text():
    msg = parse_messages(payload(text_message("secret words", sender="2348000000001")))[0]
    assert "2348000000001" not in repr(msg) and "secret" not in repr(msg)


def test_verify_signature():
    body = b'{"a":1}'
    assert verify_signature("k", body, sign("k", body))
    assert not verify_signature("k", body, sign("other", body))
    assert not verify_signature("", body, sign("", body))
    assert not verify_signature("k", body, None)


def test_whatsapp_client_builds_graph_request():
    class FakeHTTP:
        def __init__(self):
            self.calls = []

        def post(self, url, json, headers):
            self.calls.append((url, json, headers))

            class R:
                def raise_for_status(self):
                    pass

            return R()

    http = FakeHTTP()
    WhatsAppClient("TOKEN", "123456", "v21.0", http=http).send_text("234801", "hello", reply_to="wamid.Z")
    url, body, headers = http.calls[0]
    assert url == "https://graph.facebook.com/v21.0/123456/messages"
    assert headers == {"Authorization": "Bearer TOKEN"}
    assert body["to"] == "234801" and body["text"] == {"body": "hello", "preview_url": False}
    assert body["context"] == {"message_id": "wamid.Z"}


def test_whatsapp_client_needs_credentials():
    with pytest.raises(ValueError):
        WhatsAppClient("", "123")
