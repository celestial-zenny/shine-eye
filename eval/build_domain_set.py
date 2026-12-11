"""Build eval/domains.csv: a labelled set of INEC lookalike and benign domains.

The fake side is generated, not hand-picked, so it is not shaped to ShineEye's
scoring rules: the permutation families are the standard typosquatting ones
(as in the open-source dnstwist tool), applied to INEC's real domain names,
plus brand-and-keyword combinations, free-hosting and subdomain abuse, and
lookalikes that never mention INEC at all. A fixed seed makes it reproducible.

The benign side is real, well-known domains: INEC's own, Nigerian banks, media
and government sites, other countries' election bodies, legitimate agencies
abroad that are also called "INEC", and ordinary words that contain "inec".

Run: python eval/build_domain_set.py   (rewrites eval/domains.csv)
"""

from __future__ import annotations

import csv
import random
from pathlib import Path

SEED = 20261211
OUT = Path(__file__).with_name("domains.csv")

# label, tld of INEC's real domains (confirmed on INEC's homepage, 2026-11-27)
BRANDS = [("inecnigeria", "org"), ("inecelectionresults", "ng")]

KEYBOARD = {  # QWERTY neighbours, for the "replacement" family
    "a": "qwsz", "b": "vghn", "c": "xdfv", "d": "serfcx", "e": "wsdr", "f": "drtgvc", "g": "ftyhbv",
    "h": "gyujnb", "i": "ujko", "j": "huikmn", "k": "jiolm", "l": "kop", "m": "njk", "n": "bhjm",
    "o": "iklp", "p": "ol", "q": "wa", "r": "edft", "s": "awedxz", "t": "rfgy", "u": "yhji",
    "v": "cfgb", "w": "qase", "x": "zsdc", "y": "tghu", "z": "asx",
}
ASCII_LOOKALIKE = {"i": ["1", "l", "j"], "l": ["1", "i"], "o": ["0"], "e": ["3"], "a": ["4"], "g": ["q", "9"],
                   "n": ["m", "rn"], "m": ["rn", "nn"], "c": ["e"], "s": ["5"], "t": ["7"]}
UNICODE_LOOKALIKE = {"i": "і", "e": "е", "o": "о", "a": "а", "c": "с", "p": "р"}
VOWELS = "aeiou"
SCAM_WORDS = ["pvc", "cvr", "voter", "verify", "verification", "portal", "update", "recruitment", "adhoc",
              "grant", "payment", "collection", "register", "registration", "staff", "jobs", "2027", "online",
              "support", "help", "check", "status", "apply"]
CHEAP_TLDS = ["xyz", "online", "site", "top", "live", "click", "info", "icu", "buzz", "shop"]
COMMON_TLDS = ["com", "org", "net", "ng", "com.ng", "org.ng", "co"]
FREE_HOSTS = ["blogspot.com", "netlify.app", "vercel.app", "github.io", "pages.dev", "web.app",
              "firebaseapp.com", "wixsite.com", "weebly.com", "000webhostapp.com", "glitch.me"]
# Lookalikes that impersonate INEC services without the word "inec" (a known blind spot for brand matching).
NO_BRAND = ["pvc-collection-ng.com", "nigeria-voters-portal.online", "cvr-registration2027.xyz",
            "voters-card-verify.com", "naija-pvc-status.site", "electoral-commission-ng.org",
            "nigeria-election-grant.top", "adhoc-staff-recruitment-ng.com", "votersportal-ng.live",
            "pvc-reprint-nigeria.info", "ng-voter-update.click", "election-officer-jobs-ng.com"]


def omission(s):  return {s[:i] + s[i + 1:] for i in range(len(s))}
def repetition(s): return {s[:i] + s[i] + s[i:] for i in range(len(s))}
def transposition(s): return {s[:i] + s[i + 1] + s[i] + s[i + 2:] for i in range(len(s) - 1) if s[i] != s[i + 1]}
def hyphenation(s): return {s[:i] + "-" + s[i:] for i in range(1, len(s))}
def replacement(s): return {s[:i] + c + s[i + 1:] for i, ch in enumerate(s) for c in KEYBOARD.get(ch, "")}
def insertion(s): return {s[:i] + c + s[i:] for i, ch in enumerate(s) for c in KEYBOARD.get(ch, "")}
def vowel_swap(s): return {s[:i] + v + s[i + 1:] for i, ch in enumerate(s) if ch in VOWELS for v in VOWELS if v != ch}
def homoglyph(s): return {s[:i] + c + s[i + 1:] for i, ch in enumerate(s) for c in ASCII_LOOKALIKE.get(ch, [])}


def bitsquatting(s):
    out = set()
    for i, ch in enumerate(s):
        for bit in range(8):
            c = chr(ord(ch) ^ (1 << bit))
            if c.isascii() and (c.isalnum() or c == "-") and c.islower() or c.isdigit():
                out.add(s[:i] + c + s[i + 1:])
    return out


def unicode_homoglyph(s):
    out = set()
    for i, ch in enumerate(s):
        if ch in UNICODE_LOOKALIKE:
            out.add(s[:i] + UNICODE_LOOKALIKE[ch] + s[i + 1:])
    return out


def to_ascii(label: str) -> str:
    """Punycode for IDN labels, as certificate logs show them."""
    return label.encode("idna").decode("ascii") if not label.isascii() else label


def sample(rng: random.Random, items, k: int):
    items = sorted(set(items))
    return items if len(items) <= k else rng.sample(items, k)


def fakes(rng: random.Random) -> list[tuple[str, str]]:
    rows: list[tuple[str, str]] = []
    families = [("omission", omission, 8), ("repetition", repetition, 6), ("transposition", transposition, 8),
                ("hyphenation", hyphenation, 6), ("replacement", replacement, 10), ("insertion", insertion, 8),
                ("vowel_swap", vowel_swap, 8), ("homoglyph_ascii", homoglyph, 10), ("bitsquatting", bitsquatting, 8),
                ("homoglyph_unicode", unicode_homoglyph, 6)]
    for brand, tld in BRANDS:
        for name, fn, k in families:
            for label in sample(rng, fn(brand) - {brand}, k):
                rows.append((f"{to_ascii(label)}.{tld}", name))
        # Same name on another TLD.
        for other in sample(rng, [t for t in COMMON_TLDS + CHEAP_TLDS if t != tld], 6):
            rows.append((f"{brand}.{other}", "tld_swap"))
    # Brand plus scam keywords, the commonest pattern in real phishing reports.
    for _ in range(45):
        word = rng.choice(SCAM_WORDS)
        brand = rng.choice(["inec", "inec", "inecnigeria", "inecng"])
        sep = rng.choice(["-", "", "-"])
        parts = [brand, word] if rng.random() < 0.6 else [word, brand]
        rows.append((f"{sep.join(parts)}.{rng.choice(COMMON_TLDS + CHEAP_TLDS)}", "brand_keyword"))
    for _ in range(14):
        word = rng.choice(SCAM_WORDS)
        rows.append((f"{rng.choice(['inec', 'inecnigeria', 'inec-ng'])}-{word}.{rng.choice(FREE_HOSTS)}", "free_hosting"))
    for _ in range(10):
        brand = rng.choice(["inecnigeria.org", "cvr.inecnigeria.org", "inecelectionresults.ng", "inec.gov.ng"])
        rows.append((f"{brand}.{rng.choice(['verify', 'portal', 'secure', 'login'])}-{rng.choice(['ng', 'online', 'app'])}"
                     f".{rng.choice(['com', 'xyz', 'site'])}", "subdomain_abuse"))
    for domain in NO_BRAND:
        rows.append((domain, "no_brand"))
    seen, unique = set(), []
    for domain, cat in rows:
        if domain not in seen:
            seen.add(domain)
            unique.append((domain, cat))
    return unique


GENUINE = ["inecnigeria.org", "www.inecnigeria.org", "cvr.inecnigeria.org", "inecelectionresults.ng",
           "www.inecelectionresults.ng"]
BENIGN = {
    "nigeria_finance": ["gtbank.com", "firstbanknigeria.com", "accessbankplc.com", "zenithbank.com", "ubagroup.com",
                        "opayweb.com", "paystack.com", "flutterwave.com", "moniepoint.com", "kudabank.com"],
    "nigeria_media": ["punchng.com", "vanguardngr.com", "premiumtimesng.com", "thecable.ng", "channelstv.com",
                      "guardian.ng", "dailytrust.com", "thisdaylive.com", "nairaland.com", "legit.ng",
                      "techcabal.com", "icirnigeria.org"],
    "nigeria_government": ["nimc.gov.ng", "jamb.gov.ng", "cbn.gov.ng", "ncc.gov.ng", "firs.gov.ng",
                           "statehouse.gov.ng", "lagosstate.gov.ng", "nipost.gov.ng", "nigeria.gov.ng", "efcc.gov.ng"],
    "nigeria_commerce": ["jumia.com.ng", "konga.com", "mtn.ng", "airtel.com.ng", "dstv.com", "waecdirect.org"],
    "civic_and_elections_abroad": ["yiaga.org", "iec.org.za", "ec.gov.gh", "eci.gov.in", "electoralcommission.org.uk",
                                   "eac.gov", "aceproject.org", "idea.int"],
    "other_inec_agencies": ["inec.cr", "inec.gob.pa", "www.inec.cr"],
    "contains_inec_substring": ["minecraft.net", "pinecone.io", "marinecorpstimes.com", "onlinecourses.nptel.ac.in",
                                "wineclubs.com", "routinecheck.com", "magazinecafe.com", "pinecrest.edu",
                                "genuinecars.com", "machinecraftusa.com"],
    "global_popular": ["google.com", "whatsapp.com", "facebook.com", "x.com", "wikipedia.org", "microsoft.com",
                       "github.com", "vercel.app", "netlify.app", "blogspot.com"],
}


def main() -> None:
    rng = random.Random(SEED)
    rows = [{"domain": d, "label": "fake", "category": c} for d, c in fakes(rng)]
    rows += [{"domain": d, "label": "genuine", "category": "inec_official"} for d in GENUINE]
    rows += [{"domain": d, "label": "benign", "category": c} for c, ds in BENIGN.items() for d in ds]
    with OUT.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=["domain", "label", "category"], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(f"wrote {len(rows)} rows to {OUT}")


if __name__ == "__main__":
    main()
