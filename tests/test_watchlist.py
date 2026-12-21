"""The lookalike watchlist (C3) and the precision fixes that came with it. Offline: nothing is looked up."""

import socket

import pytest
from rich.console import Console

from shineeye_hunter import watchlist, watchlist_cli
from shineeye_hunter.db import HitStore
from shineeye_hunter.scorer import FLAG_THRESHOLD, MULTI_SUFFIXES, WATCHLIST, WHITELIST, score_domain


def test_the_list_is_deterministic_and_never_lists_an_official_name():
    assert watchlist.build(WHITELIST, MULTI_SUFFIXES) == WATCHLIST
    assert len(WATCHLIST) > 500
    for name in WATCHLIST:
        assert not any(name == w or name.endswith("." + w) for w in WHITELIST), name
        assert ".." not in name and not name.startswith(("-", ".")) and not name.endswith(("-", "."))
    assert set(watchlist.summary(WATCHLIST)) <= WHITELIST
    assert {kind for _, kind in WATCHLIST.values()} <= set(watchlist.KIND_WORDS)


def test_no_typos_inside_government_only_space():
    # nec.gov.ng or inex.gov.ng could be real agencies, and only a government can register there.
    assert not [n for n in WATCHLIST if n.endswith(".gov.ng")]
    assert WATCHLIST["inec.com.ng"] == ("inec.gov.ng", "other-ending")
    assert WATCHLIST["inec-gov-ng.com"] == ("inec.gov.ng", "flattened")
    assert WATCHLIST["inec.gov.ng.com"] == ("inec.gov.ng", "appended")


@pytest.mark.parametrize("domain, official, kind", [
    ("inecnew.com", "inecnews.com", "omission"),
    ("inec-news.com", "inecnews.com", "hyphenation"),
    ("inecnigerla.org", "inecnigeria.org", "lookalike"),
    ("cvr-inecnigeria.org", "cvr.inecnigeria.org", "flattened"),
    ("inecelectionresults.com", "inecelectionresults.ng", "other-ending"),
])
def test_a_listed_name_flags_on_its_own_and_says_what_it_copies(domain, official, kind):
    result = score_domain(domain)
    assert result.flagged
    reason = f"+{watchlist.POINTS} watchlist: '{domain}' is a {kind} of '{official}'"
    assert reason in result.reasons
    assert watchlist.POINTS >= FLAG_THRESHOLD


def test_subdomains_of_a_listed_name_match_too():
    assert watchlist.match("pay.inecnew.com", WATCHLIST) == ("inecnew.com", "inecnews.com", "omission")
    assert watchlist.match("example.com", WATCHLIST) is None


def test_other_countries_government_inecs_are_not_flagged():
    for domain in ("inec.gob.pa", "www.inec.gob.pa", "inec.go.cr", "inec.gob.ec"):
        result = score_domain(domain)
        assert result.score == 0 and result.reasons[0].startswith("government domain of another country"), domain
    assert score_domain("inec.gov.ng.example").score > 0  # not a two-letter country ending


def test_bare_inec_needs_nigeria_or_election_context_to_flag():
    assert score_domain("inec.cr").score == 30 and not score_domain("inec.cr").flagged
    assert "with no Nigeria or election words" in score_domain("inectech.io").reasons[0]
    for domain in ("inec-naija.com", "inec9ja.com", "inecabuja.com", "inec.ng", "inec-pvc.com", "inec.xyz"):
        assert score_domain(domain).flagged, domain


def test_ordinary_words_with_inec_inside_get_no_brand_signal():
    for domain in ("vaccinecentre-portal.xyz", "enginecare-portal.site", "onlinecourses-nigeria.com"):
        result = score_domain(domain)
        assert not any("'inec'" in r for r in result.reasons), (domain, result.reasons)
        assert not result.flagged
    # A real lookalike hidden after an ordinary word still counts.
    assert any("embedded 'inec'" in r for r in score_domain("onlineinecportal.xyz").reasons)


def test_report_reads_the_hunter_db_and_looks_nothing_up(tmp_path, monkeypatch):
    def no_network(*_a, **_k):
        raise AssertionError("the watchlist report must not touch the network")

    monkeypatch.setattr(socket, "getaddrinfo", no_network)
    monkeypatch.setattr(socket.socket, "connect", no_network)
    db = tmp_path / "hits.db"
    store = HitStore(db)
    store.save(score_domain("inec-news.com"))
    store.save(score_domain("inec-pvc-verify.xyz"))
    store.close()
    out = tmp_path / "list.csv"
    console = Console(record=True, width=200)
    assert watchlist_cli.main(["report", "--db", str(db), "--csv", str(out)], console=console) == 0
    text = console.export_text()
    assert "inec-news[.]com" in text and "inec-pvc-verify" not in text
    assert "no DNS, no WHOIS" in text
    rows = out.read_text().splitlines()
    assert rows[0] == "lookalike,official,kind" and len(rows) == len(WATCHLIST) + 1


def test_report_without_a_db_says_so(tmp_path):
    console = Console(record=True, width=200)
    assert watchlist_cli.main(["report", "--db", str(tmp_path / "none.db")], console=console) == 0
    assert "None of these names" in console.export_text()
