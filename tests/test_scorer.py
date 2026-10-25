import pytest

from shineeye_hunter.cli import TEST_CASES
from shineeye_hunter.scorer import FLAG_THRESHOLD, is_whitelisted, normalize, score_domain


@pytest.mark.parametrize("domain,should_flag", TEST_CASES)
def test_builtin_cases(domain, should_flag):
    assert score_domain(domain).flagged is should_flag


@pytest.mark.parametrize(
    "domain",
    ["inecnigeria.org", "cvr.inecnigeria.org", "inecelectionresults.ng", "inec.gov.ng", "WWW.INECNIGERIA.ORG."],
)
def test_whitelist_scores_zero(domain):
    result = score_domain(domain)
    assert result.score == 0
    assert is_whitelisted(domain)


@pytest.mark.parametrize(
    "domain",
    ["inecnigeria.org.evil.com", "fakeinecnigeria.org", "inecnigeria.org-verify.xyz", "inec.gov.ng.portal.top"],
)
def test_whitelist_is_suffix_exact(domain):
    assert not is_whitelisted(domain)
    assert score_domain(domain).flagged


@pytest.mark.parametrize("variant", ["1nec", "lnec", "inecc", "iinec", "!nec", "in3c"])
def test_homoglyph_variants(variant):
    result = score_domain(f"{variant}-pvc.online")
    assert result.flagged, result.reasons


def test_unicode_homoglyph_is_decoded():
    domain = "іnec-pvc.com".encode("idna").decode()  # Cyrillic і
    result = score_domain(domain)
    assert result.domain == "іnec-pvc.com"
    assert result.flagged
    assert any("Unicode" in r for r in result.reasons)


def test_misspelled_keyword_counts():
    result = score_domain("portal.inecnigeria.recriutment.online")
    assert any("recruitment" in r for r in result.reasons)


def test_levenshtein_typosquat():
    result = score_domain("inecnigeria.com")
    assert result.flagged
    assert any("Levenshtein" in r for r in result.reasons)


def test_free_host_bare_domain_not_penalised():
    assert score_domain("blogspot.com").score == 0


def test_wildcard_and_case_normalised():
    assert normalize("*.Lnec-Portal.SITE.") == "lnec-portal.site"


def test_score_capped():
    assert score_domain("pvc-cvr-voter-register-inecnigeria-org.blogspot.com").score <= 100


@pytest.mark.parametrize(
    "domain",
    ["onlinecasino.xyz", "machinecraft.com", "pipelinecloud.io", "selection.xyz", "postal.com", "example.netlify.app"],
)
def test_ordinary_domains_not_flagged(domain):
    assert score_domain(domain).score < FLAG_THRESHOLD
