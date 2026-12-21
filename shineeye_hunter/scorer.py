"""Score a domain name for INEC impersonation risk (0-100).

The score is a sum of independent signals, capped at 100:

* brand      - "inec" or a lookalike of it (1nec, lnec, inecc, Cyrillic і...)
* keywords   - election words (pvc, cvr, voter, recruitment, portal, ...)
* hosting    - suspicious cheap TLDs and free subdomain hosts
* similarity - Levenshtein distance to the official INEC domains
* embedding  - an official domain pasted into a foreign one
               (pvc-inecnigeria-org.blogspot.com)

Official INEC domains (and their subdomains) are whitelisted and score 0.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

from rapidfuzz import fuzz
from rapidfuzz.distance import Levenshtein

from shineeye_hunter import official

FLAG_THRESHOLD = 40

# Official domains: exact match or any subdomain scores 0. Built from
# shineeye_hunter/data/official_domains.yaml, the only list (see shineeye_hunter/official.py).
WHITELIST: frozenset[str] = official.whitelist()

# Domains the lexical scorer cannot catch on its own (no INEC wording at all),
# seeded from takedown reports. Matching one is an automatic 100.
KNOWN_BAD: frozenset[str] = frozenset({"gvly.xyz"})

# Targets for edit-distance comparison.
LEVENSHTEIN_TARGETS: tuple[str, ...] = (
    "inecnigeria.org",
    "cvr.inecnigeria.org",
    "inecelectionresults.ng",
)

SUSPICIOUS_TLDS: frozenset[str] = frozenset(
    {
        "xyz", "online", "top", "site", "live", "click",
        "icu", "buzz", "shop", "store", "cfd", "sbs", "rest", "cyou",
        "monster", "lol", "quest", "bond", "support", "info", "work",
    }
)

FREE_HOSTS: frozenset[str] = frozenset(
    {
        "blogspot.com", "netlify.app", "vercel.app", "github.io", "pages.dev",
        "web.app", "firebaseapp.com", "weebly.com", "wixsite.com",
        "000webhostapp.com", "glitch.me", "herokuapp.com", "onrender.com",
        "wordpress.com", "godaddysites.com", "square.site", "replit.app",
    }
)

# Election words: canonical name -> (weight, spellings). Long words are also
# matched fuzzily so misspellings like "recriutment" still count.
KEYWORDS: dict[str, tuple[int, tuple[str, ...]]] = {
    "pvc": (10, ("pvc",)),
    "cvr": (10, ("cvr",)),
    "voter": (10, ("voter",)),
    "register": (10, ("register", "registration")),
    "adhoc": (10, ("adhoc",)),
    "recruitment": (10, ("recruitment",)),
    "portal": (10, ("portal",)),
    "nigeria": (10, ("nigeria",)),
    "election": (10, ("election",)),
    "irev": (10, ("irev",)),
}
FUZZY_MIN_LEN = 8
FUZZY_CUTOFF = 85
KEYWORD_CAP = 30

# Multi-label public suffixes we care about, so "inec.com.ng" is treated as
# the registrable name "inec" + suffix "com.ng".
MULTI_SUFFIXES: frozenset[str] = frozenset(
    {
        "com.ng", "org.ng", "gov.ng", "edu.ng", "net.ng", "name.ng", "mil.ng",
        "sch.ng", "mobi.ng", "co.uk", "org.uk", "com.gh", "co.za",
    }
)

# Unicode characters that render like Latin letters.
UNICODE_CONFUSABLES: dict[str, str] = {
    # Cyrillic
    "а": "a", "е": "e", "і": "i", "ї": "i", "о": "o", "р": "p", "с": "c",
    "у": "y", "х": "x", "ԁ": "d", "ӏ": "l", "ѵ": "v", "к": "k", "м": "m",
    "н": "h", "п": "n", "т": "t", "ѕ": "s", "ј": "j", "ԛ": "q", "ԝ": "w",
    # Greek
    "α": "a", "ε": "e", "ι": "i", "ο": "o", "ν": "v", "κ": "k", "ρ": "p",
    "τ": "t", "υ": "u", "η": "n", "ϲ": "c",
    # Latin oddities
    "ı": "i", "ɩ": "i", "ℹ": "i", "ⅰ": "i",
}

# ASCII lookalikes used when hunting for "inec" specifically.
ASCII_LOOKALIKES = str.maketrans({"1": "i", "l": "i", "|": "i", "!": "i", "3": "e", "0": "o"})

TOKEN_SPLIT = re.compile(r"[.\-_]+")


@dataclass
class ScoreResult:
    domain: str
    score: int
    reasons: list[str] = field(default_factory=list)

    @property
    def flagged(self) -> bool:
        return self.score >= FLAG_THRESHOLD


def normalize(domain: str) -> str:
    """Lowercase, strip wildcards/trailing dots and decode punycode labels."""
    domain = domain.strip().lower().rstrip(".")
    if domain.startswith("*."):
        domain = domain[2:]
    if "xn--" in domain:
        labels = []
        for label in domain.split("."):
            if label.startswith("xn--"):
                try:
                    label = label.encode("ascii").decode("idna")
                except UnicodeError:
                    pass
            labels.append(label)
        domain = ".".join(labels)
    return domain


def skeleton(text: str) -> str:
    """Map Unicode homoglyphs and accented letters to plain ASCII."""
    text = "".join(UNICODE_CONFUSABLES.get(ch, ch) for ch in text)
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def split_domain(domain: str) -> tuple[str, str]:
    """Split into (registrable domain, public suffix)."""
    labels = domain.split(".")
    if len(labels) >= 3 and ".".join(labels[-2:]) in MULTI_SUFFIXES:
        return ".".join(labels[-3:]), ".".join(labels[-2:])
    if len(labels) >= 2:
        return ".".join(labels[-2:]), labels[-1]
    return domain, ""


def _matches_suffix(domain: str, suffixes: frozenset[str]) -> str | None:
    for suffix in suffixes:
        if domain == suffix or domain.endswith("." + suffix):
            return suffix
    return None


def is_whitelisted(domain: str) -> bool:
    return _matches_suffix(normalize(domain), WHITELIST) is not None


def _collapse_repeats(token: str) -> str:
    return re.sub(r"(.)\1+", r"\1", token)


def _brand_signal(tokens: list[str], has_context: bool) -> tuple[int, str | None]:
    """Strongest "inec" signal found across tokens."""
    best: tuple[int, str | None] = (0, None)
    for token in tokens:
        lookalike = _collapse_repeats(token.translate(ASCII_LOOKALIKES))
        if token.startswith("inec"):
            hit = (40, f"brand 'inec' in '{token}'")
        elif lookalike.startswith("inec"):
            hit = (35, f"homoglyph/typo of 'inec' in '{token}'")
        elif "inec" in token:
            # Mid-word "inec" is common in ordinary words (onlinecasino,
            # machinecraft), so it only counts strongly with election context.
            hit = (25 if has_context else 10, f"embedded 'inec' in '{token}'")
        elif has_context and len(token) >= 4 and Levenshtein.distance(token[:4], "inec") == 1:
            hit = (25, f"one-letter typo of 'inec' in '{token}'")
        else:
            continue
        if hit[0] > best[0]:
            best = hit
    return best


def _keyword_matches(word: str, token: str) -> bool:
    if word in token:
        return True
    return (
        len(word) >= FUZZY_MIN_LEN
        and len(token) >= len(word) - 1
        and fuzz.partial_ratio(word, token, score_cutoff=FUZZY_CUTOFF) > 0
    )


def _keyword_signal(tokens: list[str]) -> tuple[int, list[str]]:
    found: dict[str, int] = {}
    for token in tokens:
        # A token can carry several words (inecnigeria, pvcportal).
        for name, (weight, spellings) in KEYWORDS.items():
            if name not in found and any(_keyword_matches(w, token) for w in spellings):
                found[name] = weight
    return min(KEYWORD_CAP, sum(found.values())), sorted(found)


def _similarity_signal(domain: str) -> tuple[int, str | None]:
    labels = domain.split(".")
    best: tuple[int, str | None] = (0, None)
    for target in LEVENSHTEIN_TARGETS:
        n = target.count(".") + 1
        candidates = {domain, ".".join(labels[-n:])}
        for candidate in candidates:
            dist = Levenshtein.distance(candidate, target, score_cutoff=3)
            if dist == 0 or dist > 3:
                continue
            points = {1: 35, 2: 30, 3: 20}[dist]
            if points > best[0]:
                best = (points, f"Levenshtein {dist} from {target}")
    return best


def _embedding_signal(domain: str) -> tuple[int, str | None]:
    """Official domain name copied into a foreign hostname."""
    flat = re.sub(r"[.\-_]", "", domain)
    for official in sorted(WHITELIST, key=len, reverse=True):
        if official.replace(".", "") in flat:
            return 25, f"contains official name '{official}'"
    return 0, None


def score_domain(domain: str) -> ScoreResult:
    raw = domain
    domain = normalize(domain)
    if not domain:
        return ScoreResult(raw, 0, ["empty"])

    if _matches_suffix(domain, WHITELIST):
        return ScoreResult(domain, 0, ["official INEC domain (whitelisted)"])

    bad = _matches_suffix(domain, KNOWN_BAD)
    if bad:
        return ScoreResult(domain, 100, [f"known malicious domain '{bad}'"])

    reasons: list[str] = []
    score = 0

    ascii_domain = skeleton(domain)
    if ascii_domain != domain:
        score += 10
        reasons.append("+10 Unicode homoglyphs (IDN)")

    tokens = [t for t in TOKEN_SPLIT.split(ascii_domain) if t]

    kw_points, words = _keyword_signal(tokens)

    points, reason = _brand_signal(tokens, has_context=bool(words))
    if reason:
        score += points
        reasons.append(f"+{points} {reason}")

    if words:
        score += kw_points
        reasons.append(f"+{kw_points} keywords: {', '.join(words)}")

    free_host = _matches_suffix(ascii_domain, FREE_HOSTS)
    if free_host and ascii_domain != free_host:
        score += 15
        reasons.append(f"+15 free hosting subdomain ({free_host})")
    else:
        _, suffix = split_domain(ascii_domain)
        tld = suffix.rsplit(".", 1)[-1]
        if tld in SUSPICIOUS_TLDS:
            score += 15
            reasons.append(f"+15 suspicious TLD .{tld}")

    points, reason = _similarity_signal(ascii_domain)
    if reason:
        score += points
        reasons.append(f"+{points} {reason}")

    points, reason = _embedding_signal(ascii_domain)
    if reason:
        score += points
        reasons.append(f"+{points} {reason}")

    return ScoreResult(domain, min(100, score), reasons)
