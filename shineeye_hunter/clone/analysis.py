"""Turn a page capture into a clone score and a combined risk score.

clone_score (0-100) is the sum of, capped at 100:

* visual    up to 50  cosine similarity to the closest reference screenshot
* wording   up to 30  INEC names and election phrases in the page text/title
* logo      up to 20  images, SVGs or favicons labelled as INEC
* harvest   up to 15  fields asking for NIN, BVN, card details or passwords

The final risk merges it with the worst domain score among the requested
and final hosts as a noisy-OR,
``100 * (1 - (1 - d/100) * (1 - c/100))``, so either signal alone can carry
a page to high risk and the two together push it higher than both. A page
that ends on an official INEC domain gets a clone score of 0.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

import numpy as np

from shineeye_hunter.clone.capture import PageCapture
from shineeye_hunter.clone.embedding import Embedder, above_the_fold, cosine, load_image
from shineeye_hunter.scorer import is_whitelisted, score_domain

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp"}

VISUAL_MAX = 50
WORDING_CAP = 30
LOGO_POINTS = 20
HARVEST_CAP = 15

# (pattern, points, label). Matched case-insensitively against title + text.
WORDING: list[tuple[re.Pattern[str], int, str]] = [
    (re.compile(r"independent\s+national\s+electoral\s+commission"), 20, "INEC full name"),
    (re.compile(r"\binec\b"), 10, "'INEC'"),
    (re.compile(r"permanent\s+voter'?s?\s+card|\bpvc\b"), 5, "PVC"),
    (re.compile(r"continuous\s+voter'?s?\s+registration|\bcvr\b"), 5, "CVR"),
    (re.compile(r"ad[\s-]?hoc\s+(staff|recruitment|personnel)"), 5, "ad-hoc recruitment"),
    (re.compile(r"polling\s+units?"), 5, "polling unit"),
    (re.compile(r"\birev\b|result\s+viewing\s+portal"), 5, "IReV"),
    (re.compile(r"federal\s+republic\s+of\s+nigeria"), 5, "Federal Republic of Nigeria"),
]

LOGO_PATTERN = re.compile(r"inec|electoral[\s_-]*commission", re.I)

# (pattern, points, label). Matched against input name/id/placeholder/type.
HARVEST: list[tuple[re.Pattern[str], int, str]] = [
    (re.compile(r"\bbvn\b|bank\s*verification", re.I), 10, "BVN"),
    (re.compile(r"\bnin\b|national\s*identification", re.I), 5, "NIN"),
    (re.compile(r"card[\s_-]*(number|no)|\bcvv\b|\bcvc\b|expiry|\batm\b|cc-number", re.I), 10, "card details"),
    (re.compile(r"\bpin\b", re.I), 5, "PIN"),
    (re.compile(r"\bpassword\b", re.I), 5, "password"),
]


@dataclass
class Reference:
    path: Path
    full: np.ndarray
    top: np.ndarray


@dataclass
class CloneResult:
    clone_score: int
    reasons: list[str] = field(default_factory=list)
    visual_similarity: float | None = None
    closest_reference: str | None = None


@dataclass
class ScanResult:
    url: str
    final_url: str
    domain: str
    domain_score: int
    domain_reasons: list[str]
    clone: CloneResult
    risk_score: int
    notes: list[str] = field(default_factory=list)
    fingerprint_id: int | None = None
    campaign: dict | None = None  # set when the scan was stored (see campaigns)

    @property
    def verdict(self) -> str:
        if self.risk_score >= 70:
            return "HIGH"
        if self.risk_score >= 40:
            return "MEDIUM"
        return "LOW"

    def as_dict(self) -> dict:
        return {
            "url": self.url,
            "final_url": self.final_url,
            "domain": self.domain,
            "risk_score": self.risk_score,
            "verdict": self.verdict,
            "domain_score": self.domain_score,
            "domain_reasons": self.domain_reasons,
            "clone_score": self.clone.clone_score,
            "clone_reasons": self.clone.reasons,
            "visual_similarity": self.clone.visual_similarity,
            "closest_reference": self.clone.closest_reference,
            "notes": self.notes,
            "fingerprint_id": self.fingerprint_id,
            "campaign": self.campaign,
        }


def load_references(directory: str | Path, embedder: Embedder) -> list[Reference]:
    directory = Path(directory)
    if not directory.is_dir():
        return []
    refs = []
    for path in sorted(directory.iterdir()):
        if path.suffix.lower() not in IMAGE_SUFFIXES:
            continue
        image = load_image(path.read_bytes())
        refs.append(Reference(path, embedder.embed(image), embedder.embed(above_the_fold(image))))
    return refs


def visual_signal(
    screenshot: bytes, references: list[Reference], embedder: Embedder
) -> tuple[int, float | None, str | None]:
    """Points, best similarity and the reference it came from."""
    if not references:
        return 0, None, None
    image = load_image(screenshot)
    full = embedder.embed(image)
    top = embedder.embed(above_the_fold(image))
    best_sim, best_ref = -1.0, None
    for ref in references:
        # Clones often copy the header and hero exactly but differ further
        # down, so the above-the-fold match counts as much as the full page.
        sim = max(cosine(full, ref.full), cosine(top, ref.top))
        if sim > best_sim:
            best_sim, best_ref = sim, ref.path.name
    fraction = (best_sim - embedder.low) / (embedder.high - embedder.low)
    points = round(VISUAL_MAX * min(1.0, max(0.0, fraction)))
    return points, best_sim, best_ref


def wording_signal(title: str, text: str) -> tuple[int, list[str]]:
    haystack = f"{title}\n{text}".lower()
    found = [(points, label) for pattern, points, label in WORDING if pattern.search(haystack)]
    return min(WORDING_CAP, sum(p for p, _ in found)), [label for _, label in found]


def logo_signal(images: list[str], icons: list[str]) -> str | None:
    for attrs in images:
        if LOGO_PATTERN.search(attrs):
            return f"INEC-labelled image ({_shorten(attrs)})"
    for href in icons:
        if LOGO_PATTERN.search(href):
            return f"INEC favicon ({_shorten(href)})"
    return None


def harvest_signal(inputs: list[str]) -> tuple[int, list[str]]:
    found: dict[str, int] = {}
    for field_desc in inputs:
        for pattern, points, label in HARVEST:
            if label not in found and pattern.search(field_desc):
                found[label] = points
    return min(HARVEST_CAP, sum(found.values())), sorted(found)


def score_clone(
    capture: PageCapture, references: list[Reference], embedder: Embedder
) -> CloneResult:
    reasons: list[str] = []
    score = 0

    points, sim, ref = visual_signal(capture.screenshot, references, embedder)
    if sim is None:
        reasons.append("no reference screenshots loaded; visual check skipped")
    else:
        score += points
        reasons.append(f"+{points} visual similarity {sim:.2f} to {ref} ({embedder.name})")

    points, labels = wording_signal(capture.title, capture.text)
    if labels:
        score += points
        reasons.append(f"+{points} INEC wording: {', '.join(labels)}")

    logo = logo_signal(capture.images, capture.icons)
    if logo:
        score += LOGO_POINTS
        reasons.append(f"+{LOGO_POINTS} {logo}")

    points, labels = harvest_signal(capture.inputs)
    if labels:
        score += points
        reasons.append(f"+{points} asks for {', '.join(labels)}")

    return CloneResult(min(100, score), reasons, sim, ref)


def combine(domain_score: int, clone_score: int) -> int:
    d, c = domain_score / 100, clone_score / 100
    return round(100 * (1 - (1 - d) * (1 - c)))


def host_of(url: str) -> str:
    return (urlsplit(url).hostname or "").lower()


def analyse(capture: PageCapture, references: list[Reference], embedder: Embedder) -> ScanResult:
    hosts = [h for h in dict.fromkeys([host_of(capture.url), host_of(capture.final_url)]) if h]
    notes = []
    if host_of(capture.final_url) != host_of(capture.url):
        notes.append(f"redirected to {capture.final_url}")
    if capture.load_timed_out:
        notes.append("page did not finish loading before the timeout; captured what rendered")
    refused = getattr(capture, "refused_connections", [])
    if refused:
        notes.append(f"refused {len(refused)} connection(s) to non-public addresses, e.g. {refused[0]}")
    if capture.blocked_requests:
        notes.append(f"blocked {len(capture.blocked_requests)} non-GET request(s), e.g. {capture.blocked_requests[0]}")

    # Score every host the page went through and keep the worst.
    domain_results = [score_domain(h) for h in hosts] or [score_domain("")]
    worst = max(domain_results, key=lambda r: r.score)

    if hosts and is_whitelisted(hosts[-1]):
        # The page shown is the real INEC site, so it cannot be a clone. A
        # lookalike domain that redirected here still keeps its domain score.
        clone = CloneResult(0, ["final page is on an official INEC domain"])
    else:
        clone = score_clone(capture, references, embedder)
    risk = combine(worst.score, clone.clone_score)

    return ScanResult(
        url=capture.url,
        final_url=capture.final_url,
        domain=worst.domain,
        domain_score=worst.score,
        domain_reasons=worst.reasons,
        clone=clone,
        risk_score=risk,
        notes=notes,
    )


def _shorten(text: str, limit: int = 60) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1] + "…"
