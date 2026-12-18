"""The INEC press release check: parsing inecnigeria.org/press, matching messages, replies (offline)."""

import json

import pytest

pytest.importorskip("yaml")

from shineeye_hunter.bot.checker import Checker
from shineeye_hunter.bot.config import BotConfig
from shineeye_hunter.bot.service import Bot
from shineeye_hunter.bot.statements import (
    BUNDLED,
    PRESS_INDEX,
    Statement,
    StatementLibrary,
    changed_details,
    describe,
    fetch_statements,
    http_fetch,
    looks_like_statement,
    parse_index,
    parse_release,
    statement_cue,
)
from shineeye_hunter.bot.store import hash_sender
from shineeye_hunter.bot.translations import Translations
from shineeye_hunter.bot.whatsapp import IncomingMessage
from shineeye_hunter.cli import main

PVC = Statement(
    title="DEVOLUTION OF PERMANENT VOTER CARD (PVC) COLLECTION TO REGISTRATION AREAS (WARDS) NATIONWIDE",
    url="https://inecnigeria.org/press/devolution-of-pvc-collection",
    date="2026-12-06",
    text=("PVC collection will take place in all Registration Areas (Wards) nationwide for one week, from "
          "Monday, 7th to Sunday, 13th December, 2026, between 9.00am and 3.00pm daily. After this period, PVC "
          "collection will return to the Commission's LGA offices nationwide from Monday, 14th to Thursday, "
          "31st December, 2026, excluding public holidays."),
)
MOCK = Statement(
    title="INEC SETS 28TH NOVEMBER, 2026 FOR NATIONWIDE MOCK ACCREDITATION EXERCISE",
    url="https://inecnigeria.org/press/inec-sets-28th-november-2026-for-nationwide-mock-accreditation-exercise",
    date="2026-11-17",
    text=("The Commission will conduct a nationwide mock accreditation exercise on Saturday, 28th November, 2026 "
          "in selected polling units across the country, to test the voter accreditation devices and procedures "
          "ahead of the general election."),
)
RECRUIT = Statement(  # published as a picture: no text
    title="INEC 2026 RECRUITMENT EXERCISE (PERMANENT STAFF)",
    url="https://inecnigeria.org/press/inec-2026-recruitment-exercise-permanent-staff",
    date="2026-07-20",
)
LIBRARY = StatementLibrary([PVC, MOCK, RECRUIT], fetched_at="2026-12-18T15:00:00+00:00")


# ---- deciding what to check -----------------------------------------------------------------------

@pytest.mark.parametrize("text,cue", [
    ("PRESS RELEASE: INEC postpones the election", "formal"),
    ("INEC has extended PVC collection", "formal"),
    ("INEC says it will work with the police", "soft"),
    ("INEC has issued a clarification on the register", "soft"),
    ("Please check your PVC status today", None),       # no INEC
    ("INEC", None),                                     # no cue, too short
])
def test_statement_cue(text, cue):
    assert statement_cue(text) == cue
    assert looks_like_statement(text) is (cue is not None)


def test_not_checked_without_inec_or_releases():
    assert LIBRARY.check("The governor postponed the rally to 3rd January") is None
    assert StatementLibrary().check("INEC postpones the election to 3rd March") is None
    assert LIBRARY.check("INEC says hello") is None  # soft and too short to compare


# ---- matching -----------------------------------------------------------------------------------

def test_forwarded_real_release_matches():
    text = ("INEC: PVC collection will take place in all Registration Areas (Wards) nationwide for one week, from "
            "Monday 7th to Sunday 13th December 2026, between 9am and 3pm daily.")
    result = LIBRARY.check(text)
    assert result.status == "matched"
    assert result.statement is PVC and result.changed == []


def test_changed_date_is_caught():
    text = ("PRESS RELEASE: INEC announces that PVC collection in all registration areas (wards) nationwide "
            "has been extended to 31st January 2027.")
    result = LIBRARY.check(text)
    assert result.status == "changed" and result.statement is PVC
    assert result.changed == ["31 January"]
    assert result.formal


def test_added_fee_is_caught():
    text = ("INEC press release: PVC collection in wards nationwide from 7th to 13th December 2026. Each voter "
            "must pay N2,000 processing fee at the registration area.")
    result = LIBRARY.check(text)
    assert result.status == "changed" and result.changed == ["₦2,000"]


def test_new_date_for_a_set_date_is_caught():
    result = LIBRARY.check("INEC sets 5th December 2026 for nationwide mock accreditation exercise")
    assert result.status == "changed" and result.statement is MOCK
    assert result.changed == ["5 December"]
    assert LIBRARY.check("INEC sets 28th November 2026 for nationwide mock accreditation exercise").status == "matched"


def test_pdf_only_release_counts_as_picture_only():
    pdf = Statement("UPDATED LIST OF CANDIDATES FOR 2027 PRESIDENTIAL ELECTION", "https://inecnigeria.org/press/l",
                    "2026-10-31", "Attached Official Document (PDF)\nDownload")
    result = StatementLibrary([pdf]).check("INEC announces updated list of candidates for 2027 presidential "
                                           "election on 3rd November")
    assert result.status == "related" and result.changed == []


def test_picture_only_release_is_related_not_matched():
    """Only the title of a release published as a picture can be compared, so its details can't be vouched for."""
    result = LIBRARY.check("INEC announces 2026 recruitment exercise for permanent staff, deadline 30th December")
    assert result.status == "related" and result.statement is RECRUIT


def test_unknown_formal_announcement_is_not_found():
    result = LIBRARY.check("BREAKING: INEC has postponed the 2027 presidential election by two weeks")
    assert result.status == "not_found" and result.formal
    assert result.checked_to == "2026-12-18"


def test_unknown_soft_claim_is_not_found_but_not_formal():
    text = "Police arrest two suspects for vote buying in a Lagos ward, INEC says it will cooperate with agencies"
    result = LIBRARY.check(text)
    assert result.status == "not_found" and not result.formal


def test_changed_details_reads_dates_times_and_money():
    assert changed_details("from 7th to 13th December, 9am to 3pm", PVC) == []
    assert changed_details("on 13/12/2026 at 9.00am", PVC) == []
    assert changed_details("on 15th December at 10am, pay ₦500", PVC) == ["15 December", "10:00am", "₦500"]
    assert changed_details("published December 6", PVC) == []  # the release's own date


def test_describe():
    assert describe(MOCK) == "“INEC SETS 28TH NOVEMBER, 2026 FOR NATIONWIDE MOCK ACCREDITATION EXERCISE” (17 November 2026)"
    assert describe(Statement("A", "u")) == "“A”"
    assert describe(Statement("X" * 200, "u")).endswith("…”")


# ---- the bot's verdict ----------------------------------------------------------------------------

def checker():
    return Checker(statements=LIBRARY)


def test_verdict_matches_inec():
    v = checker().check("INEC sets 28th November 2026 for nationwide mock accreditation exercise")
    assert v.verdict == "MATCHES_INEC"
    assert v.reasons[0][0] == "statement_matched"
    assert v.reasons[0][1]["url"] == MOCK.url
    assert v.as_dict()["statement"]["status"] == "matched"


def test_verdict_changed_is_suspicious_and_first():
    v = checker().check("PRESS RELEASE: INEC announces PVC collection in all wards nationwide extended to 31st January 2027.")
    assert v.verdict == "SUSPICIOUS"
    assert v.reasons[0][0] == "statement_changed"
    assert v.reasons[0][1]["details"] == "31 January"


def test_verdict_not_found_formal_is_suspicious():
    v = checker().check("BREAKING: INEC has postponed the 2027 presidential election by two weeks")
    assert v.verdict == "SUSPICIOUS"
    assert v.reasons == [("statement_not_found", {"day": "18 December 2026"})]


def test_verdict_soft_not_found_is_only_a_note():
    v = checker().check("Police arrest two suspects for vote buying in a Lagos ward, INEC says it will cooperate")
    assert v.verdict == "NO_SIGNS"
    assert v.reasons[0][0] == "statement_unconfirmed"


def test_scam_on_top_of_a_real_release_stays_a_warning():
    v = checker().check("INEC announces PVC collection in all wards nationwide from 7th to 13th December. Pay N2,000 and "
                        "send your BVN to collect. Forward to 10 groups.")
    assert v.verdict in ("SUSPICIOUS", "DANGEROUS")
    assert "statement_changed" in [key for key, _ in v.reasons]


def test_hausa_message_is_not_compared_with_english_releases():
    v = checker().check("Hukumar zabe INEC ta sanar da dage zaben 2027 zuwa watan Maris")
    assert v.statement is None


def test_no_library_no_statement_check():
    v = Checker().check("BREAKING: INEC has postponed the 2027 presidential election by two weeks")
    assert v.statement is None and v.verdict == "NO_SIGNS"


# ---- replies ------------------------------------------------------------------------------------

def test_reply_text_in_english_and_pidgin():
    t = Translations()
    v = checker().check("INEC sets 5th December 2026 for nationwide mock accreditation exercise")
    en = t.reply("en", v.verdict, v.reasons)
    assert "5 December is not in INEC's release" in en and MOCK.url in en
    pcm = t.reply("pcm", v.verdict, v.reasons)
    assert "no dey inside wetin INEC publish" in pcm
    assert t.problems() == []


def test_untranslated_lines_go_out_in_english_with_an_english_voice(tmp_path):
    t = Translations()
    reasons = [("statement_not_found", {"day": "18 December 2026"})]
    assert t.untranslated("ha", "SUSPICIOUS", reasons)
    assert not t.untranslated("ha", "SUSPICIOUS", [("payment", {})])
    assert not t.untranslated("pcm", "SUSPICIOUS", reasons)
    assert "INEC's press releases" in t.reply("ha", "SUSPICIOUS", reasons)

    bot = Bot(BotConfig(db=str(tmp_path / "bot.db"), hash_salt=b"s", reply_mode="text"),
              checker=Checker(statements=LIBRARY))
    bot.store.set_language(hash_sender("234", b"s"), "ha")
    reply = bot.respond(IncomingMessage("m1", "234", "text", "BREAKING: INEC has postponed the presidential election"))
    assert reply.language == "en"  # the voice note; the text keeps the Hausa verdict
    assert "⚠️" in reply.text and "INEC's press releases" in reply.text


def test_bot_loads_bundled_and_refreshed_releases(tmp_path):
    refreshed = StatementLibrary([MOCK], fetched_at="2026-12-19T00:00:00+00:00")
    refreshed.save(tmp_path / "inec_statements.json")
    bot = Bot(BotConfig(db=str(tmp_path / "bot.db"), hash_salt=b"s", reply_mode="text"))
    urls = {s.url for s in bot.checker.statements.statements}
    assert MOCK.url in urls and len(urls) > 1  # bundled ones too
    off = Bot(BotConfig(db=str(tmp_path / "bot2.db"), hash_salt=b"s", reply_mode="text", statements=False))
    assert off.checker.statements is None


# ---- reading inecnigeria.org ----------------------------------------------------------------------

INDEX_HTML = """<html><body><h1>Press Releases &amp; Speeches</h1>
<article class="card"><div><span>Press Release</span><span>December 06, 2026</span></div>
<a href="/press/devolution-of-pvc-collection"><h3 class="t">DEVOLUTION OF PERMANENT VOTER CARD (PVC) COLLECTION</h3></a>
<p>PVC collection will take place...</p><a href="/press/devolution-of-pvc-collection"><span>Read Full Remarks</span></a></article>
<article class="card"><div><span>Press Release</span><span></span></div>
<a href="/press/clarification-on-ai-photos"><h3>CLARIFICATION ON ALLEGED AI-GENERATED PHOTOGRAPHS</h3></a></article>
<article class="card"><a href="https://evil.example/press/x"><h3>NOT INEC</h3></a></article>
</body></html>"""

RELEASE_HTML = """<html><head><script>var x = "INEC";</script></head><body>
<nav><a>Home</a><a>News</a></nav>
<h1 class="big">DEVOLUTION OF PERMANENT VOTER CARD (PVC) COLLECTION</h1>
<div><p>PVC collection will take place in all wards from <strong>7th</strong> to 13th December, 2026.</p>
<p>The display is free.</p></div>
<a>Return to Home</a><h3>Recent Press Releases</h3><p>OTHER RELEASE</p></body></html>"""


def test_parse_index():
    assert parse_index(INDEX_HTML) == [
        ("/press/devolution-of-pvc-collection", "DEVOLUTION OF PERMANENT VOTER CARD (PVC) COLLECTION", "2026-12-06"),
        ("/press/clarification-on-ai-photos", "CLARIFICATION ON ALLEGED AI-GENERATED PHOTOGRAPHS", ""),
    ]


def test_parse_release():
    title, text = parse_release(RELEASE_HTML)
    assert title == "DEVOLUTION OF PERMANENT VOTER CARD (PVC) COLLECTION"
    assert "7th to 13th December" in text.replace("\n", " ") or "7th" in text
    assert "The display is free." in text
    assert "OTHER RELEASE" not in text and "var x" not in text and "Home" not in text.split("\n")[0]


def test_fetch_reads_only_new_releases_slowly():
    pages = {PRESS_INDEX: INDEX_HTML,
             "https://inecnigeria.org/press/devolution-of-pvc-collection": RELEASE_HTML,
             "https://inecnigeria.org/press/clarification-on-ai-photos": "<h1>CLARIFICATION</h1><p>Picture</p>"}
    asked, slept = [], []

    def get(url):
        asked.append(url)
        return pages[url]

    known = StatementLibrary([Statement("OLD TITLE", "https://inecnigeria.org/press/clarification-on-ai-photos",
                                        "", "kept text")])
    out = fetch_statements(get, known, delay=2.0, sleep=slept.append)
    assert asked == [PRESS_INDEX, "https://inecnigeria.org/press/devolution-of-pvc-collection"]
    assert slept == [2.0]
    assert out[0].date == "2026-12-06" and "The display is free." in out[0].text
    assert out[1].text == "kept text"


def test_fetch_stops_at_max_pages():
    def get(url):
        return INDEX_HTML if url == PRESS_INDEX else RELEASE_HTML

    out = fetch_statements(get, None, max_pages=1, delay=0, sleep=lambda s: None)
    assert out[0].text and out[1].text == ""  # second kept with its title only


def test_http_fetch_refuses_other_pages():
    pytest.importorskip("httpx")
    get = http_fetch()
    for url in ("https://cvr.inecnigeria.org/", "https://inecelectionresults.ng/", "https://evil.example/press"):
        with pytest.raises(ValueError):
            get(url)


def test_save_and_load_round_trip(tmp_path):
    LIBRARY.save(tmp_path / "s.json")
    newer = StatementLibrary([Statement(MOCK.title, MOCK.url, MOCK.date, "new text")], "2026-12-19T00:00:00+00:00")
    newer.save(tmp_path / "t.json")
    loaded = StatementLibrary.load(tmp_path / "s.json", tmp_path / "t.json", tmp_path / "missing.json")
    assert len(loaded.statements) == 3
    assert next(s for s in loaded.statements if s.url == MOCK.url).text == "new text"
    assert loaded.fetched_at == "2026-12-19T00:00:00+00:00"
    assert loaded.statements[0].date == "2026-12-06"  # newest first


def test_bundled_releases_are_inec_press_pages():
    data = json.loads(BUNDLED.read_text(encoding="utf-8"))
    assert data["statements"]
    for row in data["statements"]:
        assert row["url"].startswith("https://inecnigeria.org/press/")
        assert row["title"]


def test_cli_check_and_list(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("SHINEEYE_STATEMENTS_FILE", str(tmp_path / "none.json"))
    assert main(["statements", "check", "--json", "INEC sets 28th November 2026 for nationwide mock accreditation exercise"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["status"] == "matched"
    assert main(["statements", "list", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)
