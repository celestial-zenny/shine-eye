"""One source of truth for official INEC domains (shineeye_hunter/data/official_domains.yaml)."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from shineeye_hunter import official, scorer
from shineeye_hunter.bot.checker import Checker
from shineeye_hunter.bot.registry import Registry
from shineeye_hunter.bot.translations import Translations

ROOT = Path(__file__).resolve().parents[1]
ENTRIES = official.official_domains()
REGISTRY = Registry()
CHECKER = Checker(registry=REGISTRY)  # no scanner: nothing is opened


def test_every_entry_has_a_source_and_a_date():
    assert ENTRIES
    for e in ENTRIES:
        assert e.source_url.startswith("https://inecnigeria.org/"), e.domain
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", e.verified_on), e.domain
        assert e.kind in official.KINDS


def test_scorer_whitelist_is_generated_from_the_yaml():
    assert scorer.WHITELIST == frozenset(e.domain for e in ENTRIES)


def test_bot_registry_is_the_yaml():
    assert [e.domain for e in REGISTRY.entries] == [e.domain for e in ENTRIES]
    assert {e.domain for e in REGISTRY.links} == {e.domain for e in ENTRIES if e.kind in official.SAFE_KINDS}


def test_extension_rules_match_the_yaml():
    text = (ROOT / "extension" / "rules.js").read_text(encoding="utf-8")
    rules = json.loads(text[text.index("{"):text.rindex("}") + 1])
    assert rules["whitelist"] == sorted(e.domain for e in ENTRIES)
    fresh = subprocess.run([sys.executable, str(ROOT / "extension" / "build_rules.py")], capture_output=True)
    assert fresh.returncode == 0  # rewrites the same file: a drift shows up in git and in test_extension


def test_no_old_registry_file():
    assert not (ROOT / "shineeye_hunter" / "bot" / "data" / "official_links.yaml").exists()


@pytest.mark.parametrize("url", [
    "https://inecnigeria.org",
    "https://cvr.inecnigeria.org/mypvc",
    "https://pres.inecnigeria.org",
    "https://presmobile.inecnigeria.org",  # covered as a subdomain of inecnigeria.org
    "https://inecelectionresults.ng",
])
def test_verified_sites_are_safe(url):
    verdict = CHECKER.check(url)
    assert verdict.verdict == "SAFE"
    assert verdict.links[0].scan is None


def test_adhoc_portal_reply_says_no_fee():
    verdict = CHECKER.check("https://pres.inecnigeria.org")
    assert [k for k, _ in verdict.reasons][:2] == ["official_link", "official_adhoc"]
    reply = Translations().reply("en", verdict.verdict, verdict.reasons)
    assert "INEC never charges to apply" in reply


@pytest.mark.parametrize("url", ["https://inecnews.com", "https://inec.gov.ng", "https://mail.inec.gov.ng"])
def test_newsletter_and_email_domains_are_not_safe_but_not_flagged(url):
    verdict = CHECKER.check(url)
    assert verdict.verdict == "NO_SIGNS"
    assert verdict.links[0].scan is None
    assert scorer.score_domain(verdict.links[0].host).score == 0


@pytest.mark.parametrize("url", [
    "https://inecpres-app.com.verify-ng.xyz",
    "https://inecpres-app.co",
    "https://pres.inecnigeria.org.verify-ng.xyz",
    "https://inecnews.com.ng",
    "https://inecnigeria.org-verify.top",
])
def test_lookalikes_are_not_safe(url):
    assert CHECKER.check(url).verdict != "SAFE"


def test_unverified_download_host_is_not_safe():
    # Named in INEC's 2022 and 2023 INECPRES notices, but on no inecnigeria.org page on 21 Dec 2026.
    assert "inecpres-app.com" not in scorer.WHITELIST
    assert CHECKER.check("https://inecpres-app.com/pres-app.apk").verdict != "SAFE"


def test_bad_entries_are_refused():
    base = {"domain": "x.example", "name": "X", "url": "https://x.example", "include_subdomains": False,
            "kind": "website", "purpose": "test", "source_url": "https://inecnigeria.org/", "verified_on": "2026-12-21"}
    official.parse({"domains": [base]})
    for bad in ({"kind": "shop"}, {"source_url": "https://news.example/inec"}, {"verified_on": None},
                {"domain": "x.example/path"}):
        with pytest.raises(ValueError):
            official.parse({"domains": [{**base, **bad}]})
    with pytest.raises(ValueError):
        official.parse({"domains": [base, base]})
