"""Screenshot checking: WhatsApp media download, Azure Document Intelligence OCR, and the bot wiring (offline).

Every HTTP call goes to a fake client that records it, so the tests also check where the key and the
picture are sent, and that the picture is deleted from Azure after reading.
"""

import sqlite3

import pytest

pytest.importorskip("yaml")

from shineeye_hunter.bot.config import BotConfig
from shineeye_hunter.bot.ocr import MAX_IMAGE_BYTES, DocumentReader, OcrUnavailable
from shineeye_hunter.bot.service import Bot
from shineeye_hunter.bot.whatsapp import IncomingMessage, WhatsAppClient, parse_messages

ENDPOINT = "https://shineeye-ocr.cognitiveservices.azure.com/"
RESULT = ("https://shineeye-ocr.cognitiveservices.azure.com/documentintelligence/documentModels/prebuilt-read/"
          "analyzeResults/3b31320d?api-version=2024-11-30")
KEY = "test-ocr-key"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
SCAM = "INEC NOTICE: Pay N2000 processing fee for your PVC today. Send your BVN to our agent."


class Response:
    def __init__(self, status=200, body=None, headers=None, content=b""):
        self.status_code = status
        self._body = body
        self.headers = headers or {}
        self.content = content

    def json(self):
        return self._body

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


class FakeHttp:
    """Answers from a list per method and records (method, url, headers, json) for every call."""

    def __init__(self, post=(), get=(), delete=()):
        self.answers = {"POST": list(post), "GET": list(get), "DELETE": list(delete)}
        self.calls = []

    def _answer(self, method, url, headers=None, json=None, **_):
        self.calls.append((method, url, dict(headers or {}), json))
        answer = self.answers[method].pop(0) if self.answers[method] else Response(204)
        if isinstance(answer, Exception):
            raise answer
        return answer

    def post(self, url, **kw):
        return self._answer("POST", url, **kw)

    def get(self, url, **kw):
        return self._answer("GET", url, **kw)

    def delete(self, url, **kw):
        return self._answer("DELETE", url, **kw)


def accepted(location=RESULT):
    return Response(202, headers={"Operation-Location": location})


def done(text):
    return Response(200, {"status": "succeeded", "analyzeResult": {"content": text}})


def reader(http, **kw):
    return DocumentReader(ENDPOINT, KEY, http=http, sleep=lambda s: None, **kw)


# --- the OCR client -------------------------------------------------------------------

def test_reads_text_polls_and_deletes_the_picture_from_azure():
    http = FakeHttp(post=[accepted()], get=[Response(200, {"status": "running"}), done(f"  {SCAM}  ")])
    assert reader(http).read(PNG, "image/png") == SCAM
    methods = [c[0] for c in http.calls]
    assert methods == ["POST", "GET", "GET", "DELETE"]
    post = http.calls[0]
    assert post[1].startswith("https://shineeye-ocr.cognitiveservices.azure.com/documentintelligence/"
                              "documentModels/prebuilt-read:analyze?api-version=2024-11-30")
    assert set(post[3]) == {"base64Source"}
    assert http.calls[-1][1] == RESULT  # Delete Analyze Result: the image and text are gone at once
    assert all(c[2] == {"Ocp-Apim-Subscription-Key": KEY} for c in http.calls)


def test_key_never_goes_to_another_host():
    http = FakeHttp(post=[accepted("https://evil.example/analyzeResults/1")])
    with pytest.raises(OcrUnavailable, match="not on the configured endpoint"):
        reader(http).read(PNG, "image/png")
    assert [c[0] for c in http.calls] == ["POST"]  # no GET or DELETE with the key to evil.example


@pytest.mark.parametrize("data, mime, reason", [
    (PNG, "image/webp", "not supported"),
    (PNG, "", "not supported"),
    (b"", "image/jpeg", "empty"),
    (b"x" * (MAX_IMAGE_BYTES + 1), "image/jpeg", "too large"),
])
def test_refuses_before_sending_anything(data, mime, reason):
    http = FakeHttp()
    with pytest.raises(OcrUnavailable, match=reason):
        reader(http).read(data, mime)
    assert http.calls == []


def test_failed_or_slow_reads_still_delete():
    http = FakeHttp(post=[accepted()], get=[Response(200, {"status": "failed"})])
    with pytest.raises(OcrUnavailable, match="failed"):
        reader(http).read(PNG, "image/jpeg")
    assert http.calls[-1][0] == "DELETE"

    ticks = iter(range(100))
    http = FakeHttp(post=[accepted()], get=[Response(200, {"status": "running"})] * 50)
    with pytest.raises(OcrUnavailable, match="timed out"):
        reader(http, timeout=3, clock=lambda: next(ticks)).read(PNG, "image/jpeg")
    assert http.calls[-1][0] == "DELETE"


def test_delete_errors_do_not_lose_the_answer():
    http = FakeHttp(post=[accepted()], get=[done("hello")], delete=[ConnectionError("down")])
    assert reader(http).read(PNG, "image/png") == "hello"


def test_refused_request_and_bad_endpoint():
    with pytest.raises(OcrUnavailable, match="HTTP 401"):
        reader(FakeHttp(post=[Response(401)])).read(PNG, "image/png")
    with pytest.raises(ValueError):
        DocumentReader("http://plain.example/", KEY)
    assert KEY not in repr(reader(FakeHttp()))


# --- WhatsApp media ---------------------------------------------------------------------

IMAGE_PAYLOAD = {"entry": [{"changes": [{"value": {"messages": [
    {"id": "wamid.9", "from": "2348099988877", "type": "image",
     "image": {"id": "1234567890", "mime_type": "image/jpeg", "caption": "see this"}},
]}}]}]}


def test_parse_image_message_keeps_media_id():
    [msg] = parse_messages(IMAGE_PAYLOAD)
    assert (msg.kind, msg.text, msg.media_id, msg.mime_type) == ("image", "see this", "1234567890", "image/jpeg")


def test_download_media_two_steps_with_size_limit():
    meta = Response(200, {"url": "https://lookaside.fbsbx.com/whatsapp_business/attachments/?mid=1",
                          "mime_type": "image/png", "file_size": 72})
    http = FakeHttp(get=[meta, Response(200, content=PNG)])
    client = WhatsAppClient("token", "42", http=http)
    assert client.download_media("1234567890", 1000) == (PNG, "image/png")
    assert http.calls[0][1] == "https://graph.facebook.com/v21.0/1234567890"
    assert all(c[2] == {"Authorization": "Bearer token"} for c in http.calls)

    too_big = FakeHttp(get=[Response(200, {"url": "https://x", "file_size": 5000})])
    with pytest.raises(ValueError, match="too large"):
        WhatsAppClient("token", "42", http=too_big).download_media("1", 1000)
    assert len(too_big.calls) == 1  # the file itself was never fetched
    with pytest.raises(ValueError):
        WhatsAppClient("token", "42", http=FakeHttp()).download_media("../me", 1000)


# --- the bot ------------------------------------------------------------------------------

class FakeSender:
    def __init__(self, data=PNG, mime="image/png", error=None):
        self.data, self.mime, self.error = data, mime, error
        self.downloads = []

    def download_media(self, media_id, max_bytes):
        self.downloads.append((media_id, max_bytes))
        if self.error:
            raise self.error
        return self.data, self.mime


class FakeReader:
    def __init__(self, text="", error=None):
        self.text, self.error = text, error
        self.seen = []

    def read(self, data, mime):
        self.seen.append((data, mime))
        if self.error:
            raise self.error
        return self.text


def make_bot(tmp_path, reader=None, sender=None, **config):
    cfg = BotConfig(db=str(tmp_path / "bot.db"), hash_salt=b"s", scan=False, reply_mode="text", **config)
    return Bot(cfg, sender=sender or FakeSender(), reader=reader)


def image(caption="", media_id="1234567890"):
    return IncomingMessage("wamid.9", "2348099988877", "image", caption, media_id, "image/png")


def test_screenshot_of_a_scam_is_dangerous(tmp_path):
    reader_ = FakeReader(SCAM)
    sender = FakeSender()
    reply = make_bot(tmp_path, reader_, sender).reply_to(image())
    assert reply.startswith("*🛑 DANGEROUS")
    assert sender.downloads == [("1234567890", MAX_IMAGE_BYTES)]
    assert reader_.seen == [(PNG, "image/png")]


def test_caption_and_screenshot_are_checked_together(tmp_path):
    # Neither part alone is dangerous: the caption has the link, the picture asks for payment.
    bot = make_bot(tmp_path, FakeReader("Pay N2000 processing fee for your PVC"))
    assert bot.reply_to(image(caption="register at inec-pvc.xyz")).startswith("*🛑 DANGEROUS")


def test_screenshot_language_is_detected_from_its_text(tmp_path):
    bot = make_bot(tmp_path, FakeReader("Abeg pay N2000 for una PVC sharp sharp, send am to our agent"))
    reply = bot.reply_to(image())
    assert not reply.startswith("*🛑 DANGEROUS")  # Pidgin template, not English
    assert bot.respond(image()).language == "pcm"


@pytest.mark.parametrize("reader_, sender", [
    (FakeReader(""), FakeSender()),                                    # no text in the picture
    (FakeReader(error=OcrUnavailable("OCR timed out")), FakeSender()),  # Azure failed
    (FakeReader(SCAM), FakeSender(error=RuntimeError("HTTP 404"))),     # download failed
    (None, FakeSender()),                                              # OCR not configured
])
def test_unreadable_screenshot_without_caption_asks_for_text(tmp_path, reader_, sender):
    bot = make_bot(tmp_path, reader_, sender)
    assert bot.reply_to(image()) == bot.translations.message("en", "unsupported")


def test_unreadable_screenshot_still_checks_the_caption(tmp_path):
    bot = make_bot(tmp_path, FakeReader(error=OcrUnavailable("OCR failed")))
    assert bot.reply_to(image(caption="Pay N2000 processing fee for your PVC")).startswith("*🛑 DANGEROUS")


def test_rate_limited_sender_costs_no_download(tmp_path):
    sender = FakeSender()
    bot = make_bot(tmp_path, FakeReader(SCAM), sender, max_per_hour=1)
    bot.reply_to(image())
    assert bot.reply_to(image()) == bot.translations.message("en", "rate_limited")
    assert len(sender.downloads) == 1


def test_screenshot_text_is_never_stored_or_logged(tmp_path, caplog):
    caplog.set_level("DEBUG")
    secret = "Ada Obi, pay N2000 processing fee for your PVC to 0123456789"
    bot = make_bot(tmp_path, FakeReader(secret))
    bot.reply_to(image())
    make_bot(tmp_path, FakeReader(error=OcrUnavailable("OCR failed"))).reply_to(image())
    dump = "\n".join(sqlite3.connect(tmp_path / "bot.db").iterdump())
    for leaked in ("Ada Obi", "0123456789", "2348099988877", "1234567890"):
        assert leaked not in dump and leaked not in caplog.text
    assert "screenshot not read: OCR failed" in caplog.text


def test_ocr_settings_come_from_the_environment(monkeypatch):
    monkeypatch.setenv("AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT", ENDPOINT)
    monkeypatch.setenv("AZURE_DOCUMENT_INTELLIGENCE_KEY", KEY)
    config = BotConfig.from_env()
    assert (config.ocr_endpoint, config.ocr_key) == (ENDPOINT, KEY)
    assert KEY not in repr(config) and "ocr=True" in repr(config)


def test_screenshot_reply_says_the_picture_was_not_kept(tmp_path):
    reply = make_bot(tmp_path, FakeReader(SCAM)).reply_to(image())
    assert reply.splitlines()[-1] == "🖼️ I read the text in your picture to check it. The picture was not kept."
    typed = make_bot(tmp_path).reply_to(IncomingMessage("wamid.1", "2348099988877", "text", SCAM))
    assert "🖼️" not in typed


def test_screenshot_of_a_real_inec_notice_ignores_the_phone_clock(tmp_path):
    from datetime import date

    from shineeye_hunter.bot.checker import Checker
    from shineeye_hunter.bot.statements import Statement, StatementLibrary, changed_details

    notice = Statement("INEC SETS 28TH NOVEMBER, 2026 FOR NATIONWIDE MOCK ACCREDITATION EXERCISE",
                       "https://inecnigeria.org/press/mock", "2026-11-17",
                       "The Commission will conduct a nationwide mock accreditation exercise on Saturday, 28th "
                       "November, 2026 in selected polling units across the country to test the devices.")
    # What OCR reads off a phone: the status-bar clock, today's date chip, then the forwarded notice.
    today = date.today()
    shot = (f"16:45\n{today.day} {today:%B} {today.year}\nINEC sets 28th November 2026 for nationwide mock "
            "accreditation exercise in selected polling units\n9:41 pm")
    assert changed_details(shot, notice, screenshot=True) == []
    assert changed_details(shot, notice)  # typed text keeps every detail
    assert changed_details("INEC sets 5th December 2026 for mock accreditation", notice, screenshot=True,
                           today=date(2026, 12, 18)) == ["5 December"]

    bot = make_bot(tmp_path, FakeReader(shot))
    bot.checker = Checker(statements=StatementLibrary([notice]))
    assert bot.reply_to(image()).startswith("*✅ Matches an INEC press release*")


def test_screenshot_date_chip_just_after_midnight_in_lagos(monkeypatch):
    """00:30 WAT on 22 Dec is 23:30 UTC on 21 Dec: the phone's "22 December" chip is not a changed detail."""
    from datetime import datetime, timezone

    from shineeye_hunter.bot import statements
    from shineeye_hunter.bot.statements import Statement, changed_details

    class FrozenClock(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 12, 21, 23, 30, tzinfo=timezone.utc)

    monkeypatch.setattr(statements, "datetime", FrozenClock)
    notice = Statement("INEC SETS 28TH NOVEMBER, 2026 FOR NATIONWIDE MOCK ACCREDITATION EXERCISE",
                       "https://inecnigeria.org/press/mock", "2026-11-17",
                       "The Commission will conduct a nationwide mock accreditation exercise on Saturday, "
                       "28th November, 2026.")
    shot = "00:30\n22 December 2026\nINEC sets 28th November 2026 for nationwide mock accreditation exercise"
    assert changed_details(shot, notice, screenshot=True) == []
    assert changed_details("INEC sets 22nd December 2026 for mock accreditation", notice) == ["22 December"]
