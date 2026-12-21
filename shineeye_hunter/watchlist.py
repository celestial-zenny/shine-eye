"""The lookalike watchlist: every typo, swap and lookalike of INEC's official domain names.

The same families as the open-source dnstwist tool (omission, repetition, transposition, nearby keys,
inserted letters, hyphens, swapped vowels, lookalike letters), plus other endings (inecnews.net,
inec.com.ng), flattened subdomains (cvr-inecnigeria.org) and official names with an ending added
(inec.gov.ng.com). The list is generated, never looked up: no DNS, no WHOIS, no request of any kind.

A domain whose name is on the list gets a strong signal in the score, with a reason that says
which official name it imitates and how. The browser extension and /check get the same list
through extension/rules.js, so all three agree.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable

POINTS = 45  # enough to flag on its own (FLAG_THRESHOLD is 40): an exact lookalike is strong evidence

KEYBOARD = {  # QWERTY neighbours
    "a": "qwsz", "b": "vghn", "c": "xdfv", "d": "serfcx", "e": "wsdr", "f": "drtgvc", "g": "ftyhbv",
    "h": "gyujnb", "i": "ujko", "j": "huikmn", "k": "jiolm", "l": "kop", "m": "njk", "n": "bhjm",
    "o": "iklp", "p": "ol", "q": "wa", "r": "edft", "s": "awedxz", "t": "rfgy", "u": "yhji",
    "v": "cfgb", "w": "qase", "x": "zsdc", "y": "tghu", "z": "asx",
}
LOOKALIKES = {"i": ("1", "l", "j"), "l": ("1", "i"), "o": ("0",), "e": ("3",), "a": ("4",), "g": ("q", "9"),
              "n": ("m", "rn"), "m": ("rn", "nn"), "w": ("vv",), "c": ("e",), "s": ("5",)}
VOWELS = "aeiou"
# Endings a lookalike is likely to use. The official ones are left out by the whitelist check.
ENDINGS = ("com", "net", "org", "ng", "com.ng", "org.ng", "net.ng", "co", "info", "online", "xyz", "site",
           "live", "top")
APPENDED = ("com", "co", "net", "org", "ng")
# Nobody but a government can register under these, so typos inside them are not worth listing
# (and nec.gov.ng could be a real agency).
RESTRICTED = frozenset({"gov.ng", "mil.ng", "edu.ng"})

KIND_WORDS = {
    "omission": "a letter left out",
    "repetition": "a letter doubled",
    "transposition": "two letters swapped",
    "replacement": "a letter changed to a nearby key",
    "insertion": "a letter added",
    "hyphenation": "a hyphen added",
    "vowel-swap": "a vowel changed",
    "lookalike": "a lookalike letter",
    "other-ending": "the same name with another ending",
    "flattened": "the dots turned into hyphens or removed",
    "appended": "an extra ending added",
}


def _label_variants(label: str) -> Iterable[tuple[str, str]]:
    n = len(label)
    for i in range(n):
        yield label[:i] + label[i + 1:], "omission"
        yield label[:i] + label[i] + label[i:], "repetition"
        if i < n - 1 and label[i] != label[i + 1]:
            yield label[:i] + label[i + 1] + label[i] + label[i + 2:], "transposition"
        for k in KEYBOARD.get(label[i], ""):
            yield label[:i] + k + label[i + 1:], "replacement"
            yield label[:i] + k + label[i:], "insertion"
        if 0 < i:
            yield label[:i] + "-" + label[i:], "hyphenation"
        if label[i] in VOWELS:
            for v in VOWELS:
                if v != label[i]:
                    yield label[:i] + v + label[i + 1:], "vowel-swap"
        for look in LOOKALIKES.get(label[i], ()):
            yield label[:i] + look + label[i + 1:], "lookalike"


def _split(domain: str, multi_suffixes: frozenset[str]) -> tuple[str, str]:
    """(label, suffix) of the registrable name: inec.gov.ng -> (inec, gov.ng)."""
    labels = domain.split(".")
    if len(labels) >= 3 and ".".join(labels[-2:]) in multi_suffixes | RESTRICTED:
        return labels[-3], ".".join(labels[-2:])
    return labels[-2], labels[-1]


def _covered(domain: str, whitelist: frozenset[str]) -> bool:
    return any(domain == w or domain.endswith("." + w) for w in whitelist)


def build(whitelist: frozenset[str], multi_suffixes: frozenset[str]) -> dict[str, tuple[str, str]]:
    """{lookalike: (official name it imitates, kind)}, sorted. Deterministic: same input, same list."""
    out: dict[str, tuple[str, str]] = {}

    def add(candidate: str, official: str, kind: str) -> None:
        candidate = candidate.strip("-.")
        if (
            not candidate or ".." in candidate or "-." in candidate or ".-" in candidate
            or _covered(candidate, whitelist) or candidate in out
        ):
            return
        out[candidate] = (official, kind)

    for official in sorted(whitelist):
        label, suffix = _split(official, multi_suffixes)
        registrable = f"{label}.{suffix}"
        if registrable != official:
            # A subdomain (cvr.inecnigeria.org): its flattened forms are the lookalikes worth listing.
            sub = official[: -len(registrable) - 1].replace(".", "-")
            for joiner in ("-", ""):
                flat = f"{sub}{joiner}{label}"
                add(f"{flat}.{suffix}", official, "flattened")
                for ending in ENDINGS:
                    add(f"{flat}.{ending}", official, "flattened")
            continue
        if suffix not in RESTRICTED:
            for variant, kind in _label_variants(label):
                add(f"{variant}.{suffix}", official, kind)
        for ending in ENDINGS:
            if ending != suffix:
                add(f"{label}.{ending}", official, "other-ending")
        if "." in suffix:
            # inec.gov.ng: inecgov.ng, inec-gov.ng, inecgovng.com, inec-gov-ng.com
            parts = [label, *suffix.split(".")]
            for joiner in ("-", ""):
                add(f"{joiner.join(parts[:-1])}.{parts[-1]}", official, "flattened")
                for ending in ("com", "org", "net"):
                    add(f"{joiner.join(parts)}.{ending}", official, "flattened")
                    add(f"{joiner.join(parts[:-1])}.{ending}", official, "flattened")
        for ending in APPENDED:
            add(f"{official}.{ending}", official, "appended")
    return dict(sorted(out.items()))


def match(domain: str, watchlist: dict[str, tuple[str, str]]) -> tuple[str, str, str] | None:
    """(listed name, official, kind) when the domain, or a parent of it, is on the list."""
    labels = domain.split(".")
    for i in range(len(labels) - 1):
        name = ".".join(labels[i:])
        hit = watchlist.get(name)
        if hit:
            return name, hit[0], hit[1]
    return None


def reason(name: str, official: str, kind: str) -> str:
    return f"watchlist: '{name}' is a {kind} of '{official}'"


def summary(watchlist: dict[str, tuple[str, str]]) -> dict[str, Counter]:
    """{official name: Counter(kind -> how many)}."""
    out: dict[str, Counter] = {}
    for official, kind in watchlist.values():
        out.setdefault(official, Counter())[kind] += 1
    return dict(sorted(out.items()))
