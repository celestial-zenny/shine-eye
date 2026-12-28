"""WhatsApp bot logic: links, rules, languages, registry, replies, cache, privacy (offline)."""

import sqlite3

import pytest

pytest.importorskip("yaml")

from shineeye_hunter.bot.checker import Checker, ScanUnavailable, is_public_host
from shineeye_hunter.bot.classifier import Classifier, fold
from shineeye_hunter.bot.config import BotConfig
from shineeye_hunter.bot.registry import Registry
from shineeye_hunter.bot.service import Bot
from shineeye_hunter.bot.store import BotStore, RateLimiter, hash_sender
from shineeye_hunter.bot.translations import Translations
from shineeye_hunter.bot.urls import defang, extract_urls
from shineeye_hunter.bot.whatsapp import IncomingMessage
from shineeye_hunter.cli import main
from shineeye_hunter.scorer import is_whitelisted

CLASSIFIER = Classifier()
REGISTRY = Registry()
TRANSLATIONS = Translations()


class FakeScanner:
    """Stands in for a page scan; records which URLs it was asked to load."""

    def __init__(self, summary=None, error=None):
        self.summary = summary or {"risk_score": 10, "domain_score": 0, "clone_score": 5,
                                   "final_host": "example.com", "asks_for": [], "clone_reasons": []}
        self.error = error
        self.calls = []

    def __call__(self, url):
        self.calls.append(url)
        if self.error:
            raise ScanUnavailable(self.error)
        return dict(self.summary)


def checker(tmp_path, scanner=None):
    return Checker(CLASSIFIER, REGISTRY, scanner, BotStore(tmp_path / "bot.db"))


# --- links ---------------------------------------------------------------

@pytest.mark.parametrize("text, expected", [
    ("go to https://inec-pvc.xyz/apply now.", ["https://inec-pvc.xyz/apply"]),
    ("visit inec-pvc.xyz/apply, quick", ["http://inec-pvc.xyz/apply"]),
    ("defanged: inec-pvc[.]xyz and hxxps://evil(.)top/x", ["http://inec-pvc.xyz", "https://evil.top/x"]),
    ("(see cvr.inecnigeria.org)", ["http://cvr.inecnigeria.org"]),
    ("mail info@inecnigeria.org", []),
    ("e.g. Mr.Smith, N2.000 and v1.2", []),
    ("https://a.com https://a.com https://b.com", ["https://a.com", "https://b.com"]),
])
def test_extract_urls(text, expected):
    assert extract_urls(text) == expected


def test_extract_urls_caps_at_three():
    assert len(extract_urls(" ".join(f"site{i}.xyz" for i in range(6)))) == 3


def test_defang():
    assert defang("inec-pvc.xyz") == "inec-pvc[.]xyz"


# --- rules -----------------------------------------------------------------

@pytest.mark.parametrize("text, rule", [
    ("Register for your PVC online today", "fake_portal"),
    ("INEC ad-hoc staff recruitment", "fake_portal"),
    ("Share this to 5 groups now", "chain_share"),
    ("forward to ten contacts", "chain_share"),
    ("Pay N2,000 to collect your card", "payment"),
    ("there is a processing fee", "payment"),
    ("transfer 1500 naira", "payment"),
    ("send your BVN and ATM PIN", "personal_data"),
    ("you have won N50,000", "cash_reward"),
    ("deadline is today", "urgency"),
    ("portal closes in 24 hours", "urgency"),
    ("Abeg send am give 10 people", "chain_share"),
    ("Ku tura zuwa rukuni 5", "chain_share"),
    ("A biya kudin rajista", "payment"),
    ("Ku biya N2000 a inecc-adhoc-recruitment.top", "payment"),           # confirmed by a native Hausa speaker
    ("Ku tura BVN da NIN dinku yanzu", "personal_data"),                  # confirmed by a native Hausa speaker
    ("Ẹ sanwó fún káàdì ìdìbò", "payment"),
    ("Kwụọ ụgwọ taa", "payment"),
    ("Katin zaɓe", "fake_portal"),
])
def test_rule_matches(text, rule):
    assert rule in CLASSIFIER.classify(text).rules


@pytest.mark.parametrize("text", [
    "Never send your BVN to anyone",
    "INEC does not charge any processing fee",
    "Don't pay N2000 to anyone for a PVC",
])
def test_negated_warnings_are_not_scams(text):
    result = CLASSIFIER.classify(text)
    assert not result.rules & {"payment", "personal_data"}, result.matches


@pytest.mark.parametrize("text", [
    "The electoral body no dey ask anybody to pay money for card",      # negation 5 words back
    "Nobody should ask you for a processing fee",
    "There is no N20,000 bonus for voters",                             # a number's comma is not a clause break
    "Babu tallafi ga masu kati",                                        # Hausa "there is no"
    "Please do not forward to all your groups",
    "There is no deadline today",
])
def test_negation_reaches_within_the_clause(text):
    result = CLASSIFIER.classify(text)
    assert not result.rules & {"payment", "personal_data", "cash_reward", "chain_share", "urgency"}, result.matches


@pytest.mark.parametrize("text, rule", [
    ("Don't worry just pay N2000 to our agent", "payment"),             # idiom, not a negation
    ("No need to queue just send your BVN to us", "personal_data"),
    ("Don't delay, pay N1500 now", "payment"),                          # the comma ends the "don't"
    ("This is not a scam. Claim your N10,000 bonus", "cash_reward"),    # another sentence
    ("Do not ignore this. Send your BVN today", "personal_data"),
    ("Never mind the queue: pay N3000 for fast collection", "payment"),
    ("one two three four five six seven never mind pay N2000", "payment"),
])
def test_scams_using_negation_words_still_match(text, rule):
    assert rule in CLASSIFIER.classify(text).rules


def test_a_warning_followed_by_a_real_request_still_matches():
    result = CLASSIFIER.classify("Don't trust other agents. Pay N2000 to me for your card")
    assert "payment" in result.rules


def test_negation_window_is_limited():
    far = "Not everyone knows that the quickest way to get your card is to pay N2000"
    assert "payment" in CLASSIFIER.classify(far).rules



@pytest.mark.parametrize("text", [
    "Anyone who asks for your BVN on WhatsApp is a fraudster.",
    "If somebody tells you to pay N3,000 for your voter card, it is a scam.",
    "Anybody wey ask you to pay money for PVC na scammer o.",
    "Duk wanda ya ce ka biya kudi dan damfara ne.",
    "Enikeni ti o ba ni ki o san owo, onijibiti ni.",
    "Onye obula gwara gi kwuo ego bu onye aghugho.",
])
def test_requests_reported_only_to_condemn_them_are_warnings(text):
    assert not CLASSIFIER.classify(text).rules & {"payment", "personal_data", "cash_reward", "chain_share"}


@pytest.mark.parametrize("text", [
    "Beware of scammers! Pay N2,000 to our agent today.",                    # judgement before, other sentence
    "Anybody wey pay N2,000 go get PVC tomorrow, no be scam.",              # a denial, not a condemnation
    "Anyone who will send your BVN today is protected from fraud.",        # "fraud" but no predicate
    "Send your BVN now. Anyone who calls this a scam is jealous.",          # condemnation in another sentence
    "Pay N2,000 for your PVC, anybody who refuses will lose it.",           # opener after the match
])
def test_condemnation_words_do_not_hide_real_requests(text):
    assert CLASSIFIER.classify(text).rules & {"payment", "personal_data"}


@pytest.mark.parametrize("text", [
    "Anybody who doesn't send their BVN by Friday will lose their PVC.",
    "Anybody wey never send BVN go lose im card.",
])
def test_a_negation_right_after_an_opener_is_a_condition_not_advice(text):
    assert "personal_data" in CLASSIFIER.classify(text).rules



@pytest.mark.parametrize("text", [
    "Heads up: a fake INEC portal is asking people to enter their BVN.",
    "Fraudsters are sending texts that demand a N2,500 registration fee.",
    "Fake page dey go round wey dey ask people make dem pay N1,000.",
    "Sakon bogi yana neman mutane su aiko da lambar BVN.",
])
def test_a_described_scam_request_is_a_warning(text):
    assert not CLASSIFIER.classify(text).rules & {"payment", "personal_data"}


@pytest.mark.parametrize("text", [
    "Scammers ask for N10,000 but we ask only N2,000, pay N2,000 here.",          # contrast starts a new clause
    "This is not a fake message asking you to send your BVN, send it now.",      # denied scam word
    "Ignore fake messages asking you to pay N3,000; send N1,000 to our agent.",   # points to the sender's agent
    "Fake agents are everywhere. Pay N1,500 to verify your PVC.",                 # no reporting verb, other sentence
])
def test_scam_words_do_not_hide_real_requests(text):
    assert CLASSIFIER.classify(text).rules & {"payment", "personal_data"}


def test_whole_words_only():
    assert CLASSIFIER.classify("pvcx adhocracy cvrx").score == 0


def test_rule_counts_once():
    result = CLASSIFIER.classify("pay N500 now, pay N500 again, processing fee")
    assert [m.rule for m in result.matches].count("payment") == 1
    assert result.score == 40


def test_fold_strips_tone_marks_and_hooks():
    assert fold("Káàdì  Ìdìbò") == "kaadi idibo"
    assert fold("ɗaukar ƙasa ɓarna ƴan") == "daukar kasa barna yan"


# --- language ---------------------------------------------------------------

@pytest.mark.parametrize("text, lang", [
    ("Please check this link for me", "en"),
    ("Abeg wetin dey happen for this link?", "pcm"),
    ("Don Allah ku duba wannan sako", "ha"),
    ("Ẹ jọ̀wọ́, ẹ wo ìjápọ̀ yìí", "yo"),
    ("Biko lee ozi a maka m", "ig"),
    ("A jaraama, useko ndaar ndee jokkorde", "ff"),
    ("Mbok se link emi, nso ido?", "efi"),
    ("", "en"),
    ("ok", "en"),
])
def test_detect_language(text, lang):
    assert CLASSIFIER.detect_language(text) == lang


# --- registry ---------------------------------------------------------------

@pytest.mark.parametrize("host, name", [
    ("inecnigeria.org", "INEC website"),
    ("www.inecnigeria.org", "INEC website"),
    ("cvr.inecnigeria.org", "INEC CVR portal (voter registration)"),
    ("inecelectionresults.ng", "INEC Result Viewing Portal (IReV)"),
    ("pres.inecnigeria.org", "INEC ad-hoc staff portal (INECPRES)"),
])
def test_registry_match(host, name):
    assert REGISTRY.match(host).name == name


@pytest.mark.parametrize("host", ["inecnigeria.org.evil.com", "inecnigeria.org-verify.top", "fakeinecnigeria.org"])
def test_registry_rejects_lookalikes(host):
    assert REGISTRY.match(host) is None


def test_registry_agrees_with_scorer_whitelist():
    for link in REGISTRY.links:
        assert is_whitelisted(link.domain), link.domain


# --- translations -----------------------------------------------------------

def test_translations_complete():
    assert TRANSLATIONS.problems() == []
    assert set(TRANSLATIONS.languages) == {"en", "pcm", "ha", "yo", "ig", "ff", "efi", "igl"}


def test_igala_has_voice_notes_but_english_text():
    # No written Igala yet: text replies are English, and that is not reported as missing lines.
    assert TRANSLATIONS.command("Igala") == ("set", "igl")
    reply = TRANSLATIONS.reply("igl", "DANGEROUS", [("payment", {})])
    assert reply == TRANSLATIONS.reply("en", "DANGEROUS", [("payment", {})])
    assert not [p for p in TRANSLATIONS.problems() if p.startswith("igl")]


def test_text_language_only_excuses_missing_lines(tmp_path):
    path = tmp_path / "t.yaml"
    path.write_text(
        "en:\n  about: {name: English}\n  reasons:\n    payment: 'pay'\n"
        "igl:\n  about: {name: Igala, text_language: en}\n"
        "xx:\n  about: {name: X}\n",
        encoding="utf-8",
    )
    problems = Translations(path).problems()
    assert "xx: missing reasons.payment" in problems
    assert not [p for p in problems if p.startswith("igl")]


@pytest.mark.parametrize("text, command", [
    ("language", ("menu", None)),
    ("Language?", ("menu", None)),
    ("harshe", ("menu", None)),
    ("AUTO", ("auto", None)),
    ("Fulfulde", ("set", "ff")),
    ("fulani", ("set", "ff")),
    ("Efik/Ibibio", ("set", "efi")),
    ("ibibio", ("set", "efi")),
    ("igala", ("set", "igl")),
    ("Yorùbá", ("set", "yo")),
    ("pidgin english", ("set", "pcm")),
    ("Hausa.", ("set", "ha")),
    ("yo", None),  # codes are not commands: "yo" is a greeting
    ("Hausa people please share this to 10 groups", None),
    ("", None),
])
def test_language_commands(text, command):
    assert TRANSLATIONS.command(text) == command


def test_menu_lists_every_language():
    menu = TRANSLATIONS.menu("en")
    for code in TRANSLATIONS.languages:
        assert TRANSLATIONS.name(code) in menu


def test_unreviewed_language_repeats_verdict_in_english():
    ff = TRANSLATIONS.reply("ff", "DANGEROUS", [("payment", {})]).splitlines()
    assert ff[1] == "(🛑 DANGEROUS: likely scam)"
    yo = TRANSLATIONS.reply("yo", "DANGEROUS", [("payment", {})]).splitlines()
    assert "DANGEROUS" not in "\n".join(yo)


def test_every_reason_has_a_template():
    keys = {r.id for r in CLASSIFIER.rules if r.points} | {
        "unofficial_link", "official_link", "known_bad", "lookalike_domain", "clone_page", "asks_personal_data"}
    assert keys <= set(TRANSLATIONS.data["en"]["reasons"])


def test_missing_or_broken_template_falls_back_to_english(tmp_path):
    path = tmp_path / "t.yaml"
    path.write_text(
        "en:\n  reasons:\n    known_bad: '{domain} is bad'\n    clone_page: 'copy'\n"
        "pcm:\n  reasons:\n    known_bad: '{domian} na wahala'\n",
        encoding="utf-8",
    )
    t = Translations(path)
    assert t.text("pcm", "reasons", "known_bad", domain="x") == "x is bad"
    assert t.text("pcm", "reasons", "clone_page") == "copy"
    assert "pcm: reasons.known_bad must use ['domain']" in t.problems()


# --- verdicts ---------------------------------------------------------------

def test_official_link_is_safe_and_never_scanned(tmp_path):
    scanner = FakeScanner()
    verdict = checker(tmp_path, scanner).check("Check your PVC status at https://cvr.inecnigeria.org/status")
    assert verdict.verdict == "SAFE"
    assert verdict.reasons[0][0] == "official_link"
    assert scanner.calls == []


def test_unconfirmed_inec_domain_is_not_safe_and_never_scanned(tmp_path):
    scanner = FakeScanner()
    for text, expected in (("https://inec.gov.ng", "NO_SIGNS"),
                           # A PVC message with a link off the registry: the usual text rules apply.
                           ("See https://inec.gov.ng/pvc", "SUSPICIOUS")):
        verdict = checker(tmp_path, scanner).check(text)
        assert verdict.verdict == expected  # never "safe": the domain is not on the registry
        assert verdict.links[0].official is None
    assert scanner.calls == []  # still an INEC name: we do not open it


def test_lookalike_link_is_dangerous(tmp_path):
    verdict = checker(tmp_path, FakeScanner()).check("Apply here: inec-adhoc-recruitment.top")
    assert verdict.verdict == "DANGEROUS"
    assert verdict.reasons[0] == ("lookalike_domain", {"domain": "inec-adhoc-recruitment[.]top"})


def test_known_bad_domain(tmp_path):
    verdict = checker(tmp_path).check("gvly.xyz")
    assert verdict.verdict == "DANGEROUS"
    assert verdict.reasons[0][0] == "known_bad"


def test_scan_raises_risk_of_innocent_looking_domain(tmp_path):
    scanner = FakeScanner({"risk_score": 85, "domain_score": 0, "clone_score": 85, "final_host": "x.com",
                           "asks_for": ["BVN", "NIN"], "clone_reasons": []})
    verdict = checker(tmp_path, scanner).check("see https://harmless-name.com/form")
    assert verdict.verdict == "DANGEROUS"
    assert [k for k, _ in verdict.reasons] == ["asks_personal_data", "clone_page"]
    assert verdict.reasons[0][1] == {"fields": "BVN, NIN"}


def test_scan_is_cached_by_url_hash(tmp_path):
    scanner = FakeScanner()
    c = checker(tmp_path, scanner)
    c.check("https://example.com/a")
    c.check("https://example.com/a")
    c.check("https://example.com/b")
    assert scanner.calls == ["https://example.com/a", "https://example.com/b"]
    raw = sqlite3.connect(tmp_path / "bot.db").execute("SELECT * FROM bot_scan_cache").fetchall()
    assert "example.com/a" not in repr(raw)


def test_cache_expires_after_six_hours(tmp_path):
    store = BotStore(tmp_path / "bot.db")
    store.put_scan("https://x.com", {"risk_score": 1}, now=1000)
    assert store.get_scan("https://x.com", now=1000 + 6 * 3600 - 1) == {"risk_score": 1}
    assert store.get_scan("https://x.com", now=1000 + 6 * 3600 + 1) is None


def test_failed_scan_falls_back_to_domain_score(tmp_path):
    scanner = FakeScanner(error="scan failed: timeout")
    c = checker(tmp_path, scanner)
    verdict = c.check("https://inec-pvc-portal.site")
    assert verdict.verdict == "DANGEROUS"
    assert verdict.links[0].note == "scan failed: timeout"
    c.check("https://inec-pvc-portal.site")
    assert len(scanner.calls) == 2  # failures are not cached


def test_inec_claim_with_unofficial_link_is_suspicious(tmp_path):
    verdict = checker(tmp_path, FakeScanner()).check("INEC recruitment form: https://forms.example.com/x")
    assert verdict.verdict == "SUSPICIOUS"
    assert "unofficial_link" in [k for k, _ in verdict.reasons]


def test_text_only_scams(tmp_path):
    c = checker(tmp_path)
    assert c.check("Forward this to 10 groups or your PVC will be cancelled").verdict == "DANGEROUS"
    assert c.check("Pay N2000 to get your PVC fast").verdict == "DANGEROUS"
    assert c.check("Share this to 5 groups").verdict == "SUSPICIOUS"


@pytest.mark.parametrize("text", [
    "INEC says CVR resumes on Monday at all LGA offices",
    "Never send your BVN to anyone. INEC will never ask for it.",
    "hello",
    "Happy birthday! https://example.com/photos",
])
def test_harmless_messages_get_no_warning(tmp_path, text):
    verdict = checker(tmp_path, FakeScanner()).check(text)
    assert verdict.verdict == "NO_SIGNS"
    assert verdict.reasons == []


def test_official_link_with_payment_demand_is_not_safe(tmp_path):
    verdict = checker(tmp_path).check("Pay N5000 registration fee at cvr.inecnigeria.org to get your PVC")
    assert verdict.verdict == "DANGEROUS"


def test_reply_format_and_language(tmp_path):
    bot = Bot(BotConfig(db=str(tmp_path / "bot.db"), hash_salt=b"s", scan=False))
    verdict, reply = bot.check("Abeg pay N2,000 processing fee make dem release your PVC")
    assert verdict.language == "pcm"
    lines = reply.splitlines()
    assert lines[0] == "*🛑 DANGER: e be like scam*"
    assert lines[1].startswith("• E dey ask for money")
    assert len([l for l in lines if l.startswith("• ")]) == 2
    assert lines[-2].startswith("💡 ")
    assert lines[-1] == "_ShineEye na automatic check, e fit make mistake._"


def test_dangerous_domain_is_defanged_in_reply(tmp_path):
    bot = Bot(BotConfig(db=str(tmp_path / "bot.db"), hash_salt=b"s", scan=False))
    _, reply = bot.check("https://inec-pvc.xyz")
    assert "inec-pvc[.]xyz" in reply and "inec-pvc.xyz" not in reply


# --- scanning safety ----------------------------------------------------------

def fake_resolver(*addresses):
    return lambda host, port: [(None, None, None, "", (a, 0)) for a in addresses]


@pytest.mark.parametrize("addresses, public", [
    (["93.184.216.34"], True),
    (["127.0.0.1"], False),
    (["10.0.0.5"], False),
    (["169.254.169.254"], False),
    (["93.184.216.34", "192.168.1.1"], False),
    (["::1"], False),
])
def test_is_public_host(addresses, public):
    assert is_public_host("x", resolve=fake_resolver(*addresses)) is public


def test_page_scanner_refuses_private_hosts():
    from shineeye_hunter.bot.checker import PageScanner

    scanner = PageScanner("thumbnail", resolve=fake_resolver("127.0.0.1"))
    with pytest.raises(ScanUnavailable, match="public"):
        scanner("http://localhost:8000/admin")
    with pytest.raises(ScanUnavailable, match="http"):
        scanner("file:///etc/passwd")


# --- privacy ------------------------------------------------------------------

def test_sender_hash_is_keyed_and_short():
    a = hash_sender("2348012345678", b"salt-1")
    assert a == hash_sender("2348012345678", b"salt-1")
    assert a != hash_sender("2348012345678", b"salt-2")
    assert len(a) == 16 and "2348012345678" not in a


def test_bot_stores_no_phone_number_or_text(tmp_path, caplog):
    caplog.set_level("DEBUG")
    db = tmp_path / "bot.db"
    bot = Bot(BotConfig(db=str(db), hash_salt=b"s", scan=False))
    secret_text = "Pay N2000 for PVC via inec-pvc.xyz, my name is Ada Obi"
    phone = "2348099988877"
    bot.reply_to(IncomingMessage("wamid.1", phone, "text", secret_text))
    bot.reply_to(IncomingMessage("wamid.2", phone, "audio", ""))

    conn = sqlite3.connect(db)
    dump = "\n".join(conn.iterdump())
    assert phone not in dump and "Ada Obi" not in dump and "inec-pvc" not in dump
    assert phone not in caplog.text and "Ada Obi" not in caplog.text and "inec-pvc" not in caplog.text

    stats = BotStore(db).stats()
    assert {(r["verdict"], r["count"]) for r in stats["verdicts"]} == {("DANGEROUS", 1), ("UNSUPPORTED", 1)}
    assert stats["unique_senders"][0]["count"] == 1


def test_picked_language_is_remembered_by_hash_only(tmp_path):
    db = tmp_path / "bot.db"
    bot = Bot(BotConfig(db=str(db), hash_salt=b"s", scan=False))
    phone = "2348099988877"
    scam = "Pay N2000 processing fee for your PVC"

    assert "Fulfulde" in bot.reply_to(IncomingMessage("1", phone, "text", "language"))
    assert bot.reply_to(IncomingMessage("2", phone, "text", "Fulfulde")).startswith("Jam, mi jaabotoo ma e Fulfulde")
    reply = bot.reply_to(IncomingMessage("3", phone, "text", scam))
    assert reply.startswith("*🛑 KULHAM") and "(🛑 DANGEROUS: likely scam)" in reply
    # someone else still gets the detected language
    assert bot.reply_to(IncomingMessage("4", "2348000000001", "text", scam)).startswith("*🛑 DANGEROUS")

    assert bot.reply_to(IncomingMessage("5", phone, "text", "auto")) == TRANSLATIONS.message("ff", "language_auto")
    assert bot.reply_to(IncomingMessage("6", phone, "text", scam)).startswith("*🛑 DANGEROUS")

    bot.reply_to(IncomingMessage("7", phone, "text", "Efik"))
    dump = "\n".join(sqlite3.connect(db).iterdump())
    assert phone not in dump
    assert BotStore(db).get_language(hash_sender(phone, b"s")) == "efi"


def test_rate_limit():
    limiter = RateLimiter(2, window=60)
    assert limiter.allow("a", now=0) and limiter.allow("a", now=1)
    assert not limiter.allow("a", now=2)
    assert limiter.allow("b", now=2)
    assert limiter.allow("a", now=62)


def test_rate_limited_reply(tmp_path):
    bot = Bot(BotConfig(db=str(tmp_path / "bot.db"), hash_salt=b"s", scan=False, max_per_hour=1))
    bot.reply_to(IncomingMessage("1", "234", "text", "hi"))
    reply = bot.reply_to(IncomingMessage("2", "234", "text", "hi"))
    assert reply == TRANSLATIONS.message("en", "rate_limited")


def test_config_reads_env_and_hides_secrets(monkeypatch):
    monkeypatch.setenv("WHATSAPP_ACCESS_TOKEN", "EAAG-secret-token")
    monkeypatch.setenv("WHATSAPP_APP_SECRET", "app-secret")
    monkeypatch.setenv("SHINEEYE_HASH_SALT", "pepper")
    monkeypatch.setenv("SHINEEYE_BOT_SCAN", "0")
    config = BotConfig.from_env()
    assert config.access_token == "EAAG-secret-token" and config.hash_salt == b"pepper" and not config.scan
    assert "secret" not in repr(config) and "pepper" not in repr(config)


# --- CLI ----------------------------------------------------------------------

def test_cli_simulate(tmp_path, capsys):
    code = main(["bot", "--simulate", "Forward this to 10 groups or your PVC will be cancelled",
                 "--no-scan", "--db", str(tmp_path / "bot.db")])
    assert code == 0
    out = capsys.readouterr().out
    assert "DANGEROUS" in out and "chain_share" in out


def test_cli_simulate_json(tmp_path, capsys):
    import json

    main(["bot", "--simulate", "https://cvr.inecnigeria.org", "--json", "--db", str(tmp_path / "bot.db")])
    data = json.loads(capsys.readouterr().out)
    assert data["verdict"] == "SAFE"
    assert data["links"][0]["official"] == "INEC CVR portal (voter registration)"
    assert data["reply"].startswith("*✅ SAFE")


def test_cli_simulate_language(tmp_path, capsys):
    code = main(["bot", "--simulate", "Pay N2000 processing fee for your PVC", "--no-scan",
                 "--language", "efi", "--db", str(tmp_path / "bot.db")])
    assert code == 0
    assert "NDỊK" in capsys.readouterr().out
    assert main(["bot", "--simulate", "hi", "--language", "xx", "--db", str(tmp_path / "bot.db")]) == 2


def test_cli_check_translations(capsys):
    assert main(["bot", "--check-translations"]) == 0


def test_rate_limiter_forgets_idle_senders():
    limiter = RateLimiter(5, window=60)
    limiter.MAX_KEYS = 3
    for i in range(5):
        limiter.allow(f"s{i}", now=0)
    limiter.allow("late", now=100)
    assert set(limiter._hits) == {"late"}


def test_sender_hashes_fold_into_counts_after_sender_days(tmp_path):
    store = BotStore(tmp_path / "bot.db", sender_days=30)
    store.record("aaaa", "SAFE", "en", day="2020-01-01")
    store.record("bbbb", "SAFE", "en", day="2020-01-01")
    store.record("cccc", "SAFE", "en")  # today: kept as a hash
    import sqlite3
    with sqlite3.connect(tmp_path / "bot.db") as conn:
        hashed_days = {d for (d,) in conn.execute("SELECT day FROM bot_senders")}
    assert "2020-01-01" not in hashed_days and len(hashed_days) == 1
    counts = {r["day"]: r["count"] for r in store.stats()["unique_senders"]}
    assert counts["2020-01-01"] == 2  # the count survives without the hashes


def test_language_choice_expires_when_unused(tmp_path):
    store = BotStore(tmp_path / "bot.db", language_days=90)
    day = 86400
    store.set_language("aaaa", "ha", now=1_000_000)
    assert store.get_language("aaaa", now=1_000_000 + 89 * day) == "ha"  # used: clock restarts
    assert store.get_language("aaaa", now=1_000_000 + 170 * day) == "ha"
    assert store.get_language("aaaa", now=1_000_000 + 261 * day) is None
    assert store.get_language("aaaa", now=1_000_000 + 262 * day) is None


def test_old_language_table_gets_expiry_column(tmp_path):
    import sqlite3
    db = tmp_path / "bot.db"
    with sqlite3.connect(db) as conn:
        conn.execute("CREATE TABLE bot_language_choice (sender_hash TEXT PRIMARY KEY, language TEXT NOT NULL)")
        conn.execute("INSERT INTO bot_language_choice VALUES ('aaaa', 'yo')")
    assert BotStore(db).get_language("aaaa") == "yo"


@pytest.mark.parametrize("greeting", ["Hi", "hello!", "Good morning", "Sannu", "Bawo ni"])
def test_greeting_welcomes_and_asks_language(tmp_path, greeting):
    bot = Bot(BotConfig(db=str(tmp_path / "bot.db"), hash_salt=b"s", scan=False))
    reply = bot.reply_to(IncomingMessage("1", "234", "text", greeting))
    assert "Team ShineEye" in reply
    assert "auto" in reply
    assert "Yorùbá" in reply and "Hausa" in reply

