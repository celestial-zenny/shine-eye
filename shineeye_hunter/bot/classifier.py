"""Explainable election-scam rules for message text, and reply-language detection.

Rules and keyword lists live in ``data/scam_rules.yaml`` so the team can edit
them. Each rule is worth fixed points and counts once; the total decides the
text verdict (30+ suspicious, 60+ dangerous by default). Every match is
reported, so a reply can say exactly which phrase triggered which rule.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

import yaml

DATA_DIR = Path(__file__).parent / "data"
DEFAULT_RULES = DATA_DIR / "scam_rules.yaml"

LANGUAGES = ("en", "pcm", "ha", "yo", "ig", "ff", "efi")
DEFAULT_LANGUAGE = "en"
LETTER_POINTS_CAP = 4
NEGATION_WINDOW = 6  # words before a match that a negation can reach, inside one clause
# Punctuation ends a clause, and with it the reach of "not": in "Don't delay, pay N2000"
# the "don't" belongs to "delay", not to "pay".
# A comma or full stop between digits ("N50,000", "1.5") is part of a number, not a break.
_CLAUSE_BREAK = re.compile(r"[!?;:()\n]|\s[-–—]\s|(?<!\d)[.,]|[.,](?!\d)")
# A sentence ends at . ! ? ; : or a new line (a full stop between digits does not count).
_SENTENCE_BREAK = re.compile(r"[!?;:\n]|(?<!\d)\.|\.(?!\d)")
DENIAL_REACH = 3  # words before "fake" in which a negation denies it ("not a fake message")
OPENER_REACH = 2  # words between "anybody who" and a negation for it to be a condition

# Hausa hooked letters do not decompose under NFKD.
_FOLD_MAP = str.maketrans({"ɗ": "d", "ƙ": "k", "ɓ": "b", "ƴ": "y", "’": "'", "‘": "'", "`": "'", "ʼ": "'"})
_WORD_LEFT = r"(?<![\w'])"
_WORD_RIGHT = r"(?![\w'])"


def fold(text: str) -> str:
    """Lower-case, strip accents and tone marks, collapse whitespace."""
    text = text.lower().translate(_FOLD_MAP)
    text = "".join(ch for ch in unicodedata.normalize("NFKD", text) if not unicodedata.combining(ch))
    return " ".join(text.split())


def phrase_pattern(phrase: str) -> re.Pattern[str]:
    """Whole-word pattern for a folded phrase; a trailing * matches any ending."""
    phrase = fold(str(phrase))
    prefix = phrase.endswith("*")
    body = r"\s+".join(re.escape(word) for word in phrase.rstrip("*").split())
    return re.compile(_WORD_LEFT + body + (r"\w*" if prefix else _WORD_RIGHT))


@dataclass
class Rule:
    id: str
    points: int
    patterns: list[tuple[re.Pattern[str], str]]  # (pattern, label shown in output)
    negatable: bool = False


@dataclass
class Match:
    rule: str
    points: int
    matched: str  # the folded text that matched


@dataclass
class TextResult:
    score: int
    matches: list[Match] = field(default_factory=list)
    suspicious_at: int = 30
    dangerous_at: int = 60

    @property
    def rules(self) -> set[str]:
        return {m.rule for m in self.matches}

    @property
    def level(self) -> int:
        """0 no signs, 1 suspicious, 2 dangerous."""
        if self.score >= self.dangerous_at:
            return 2
        if self.score >= self.suspicious_at:
            return 1
        return 0


@dataclass
class LanguageMarkers:
    strong: list[re.Pattern[str]]
    weak: list[re.Pattern[str]]
    letters: str


class Classifier:
    def __init__(self, path: str | Path = DEFAULT_RULES) -> None:
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
        thresholds = data.get("thresholds", {})
        self.suspicious_at = int(thresholds.get("suspicious", 30))
        self.dangerous_at = int(thresholds.get("dangerous", 60))
        self.unofficial_link_points = int(data.get("unofficial_link_points", 25))
        self.negations = {fold(str(w)) for w in data.get("negations", [])}
        self.negation_patterns = [phrase_pattern(w) for w in sorted(self.negations)]
        self.non_negating = [phrase_pattern(w) for w in data.get("non_negating", [])]
        self.negation_window = int(data.get("negation_window", NEGATION_WINDOW))
        reported = data.get("reported_requests") or {}
        self.openers = [phrase_pattern(w) for w in reported.get("openers") or []]
        self.condemnations = [phrase_pattern(w) for w in reported.get("condemnations") or []]
        described = data.get("described_scams") or {}
        self.scam_words = [phrase_pattern(w) for w in described.get("scam_words") or []]
        self.reporting_verbs = [phrase_pattern(w) for w in described.get("reporting_verbs") or []]
        self.contrasts = [phrase_pattern(w) for w in described.get("contrasts") or []]
        self.self_offers = [phrase_pattern(w) for w in described.get("self_offers") or []]

        self.rules: list[Rule] = []
        for rule_id, spec in data["rules"].items():
            patterns = []
            for lang, phrases in (spec.get("phrases") or {}).items():
                if lang not in LANGUAGES:
                    raise ValueError(f"rule {rule_id}: unknown language {lang!r}")
                patterns += [(phrase_pattern(p), str(p)) for p in phrases or []]
            patterns += [(re.compile(p), "pattern") for p in spec.get("patterns") or []]
            self.rules.append(Rule(rule_id, int(spec.get("points", 0)), patterns, bool(spec.get("negatable"))))

        self.languages: dict[str, LanguageMarkers] = {
            lang: LanguageMarkers(
                [phrase_pattern(w) for w in spec.get("strong") or []],
                [phrase_pattern(w) for w in spec.get("weak") or []],
                str(spec.get("letters") or ""),
            )
            for lang, spec in (data.get("languages") or {}).items()
        }

    def _negated(self, text: str, start: int) -> bool:
        """True if a negation earlier in the same clause, at most a few words back, covers ``start``.

        "INEC no dey ask anybody to pay money" is a warning: "no" reaches "pay".
        Idioms that start with a negation word but negate nothing ("don't worry",
        "no need", "don't miss") are skipped, so "Don't worry, just pay N2000"
        and "no need to queue just pay N2000" still count as payment requests.
        """
        breaks = [m.end() for m in _CLAUSE_BREAK.finditer(text, 0, start)]
        clause = " ".join(text[breaks[-1] if breaks else 0:start].split())
        window = " ".join(clause.split()[-self.negation_window:])
        offset = len(clause) - len(window)
        for cue in self.negation_patterns:
            for found in cue.finditer(window):
                rest = window[found.start():]
                if any(idiom.match(rest) for idiom in self.non_negating):
                    continue
                if self._is_condition(clause[: offset + found.start()]):
                    continue
                return True
        return False

    def _is_condition(self, before: str) -> bool:
        """True if ``before`` ends with an opener like "anybody who", so a negation after it is a condition.

        In "Anybody who doesn't send their BVN will lose their PVC" the "doesn't"
        sets a condition for a threat; it does not advise against sending.
        """
        for opener in self.openers:
            for found in opener.finditer(before):
                if len(before[found.end():].split()) <= OPENER_REACH:
                    return True
        return False

    def _condemned(self, text: str, start: int, end: int) -> bool:
        """True if the sentence reports the request only to condemn it.

        Needs both, in one sentence: an opener before the match ("anybody who",
        "if someone", "duk wanda") and a condemning predicate after it ("is a
        scammer", "na scammer", "dan damfara ne"). "Beware of scammers! Pay N2000"
        (judgement before, other sentence), "pay N2000, no be scam" (a denial, not
        a predicate in the list) and "Pay now. Anyone who calls this a scam is
        jealous" (other sentence) still count as requests.
        """
        if not (self.openers and self.condemnations):
            return False
        breaks_before = [m.end() for m in _SENTENCE_BREAK.finditer(text, 0, start)]
        sentence_start = breaks_before[-1] if breaks_before else 0
        after_break = _SENTENCE_BREAK.search(text, end)
        sentence_end = after_break.start() if after_break else len(text)
        before, after = text[sentence_start:start], text[end:sentence_end]
        return any(o.search(before) for o in self.openers) and any(c.search(after) for c in self.condemnations)

    def _described(self, text: str, start: int) -> bool:
        """True if the clause describes a scam's request instead of making one.

        Needs, earlier in the same clause, a scam word ("fake", "fraudsters",
        "bogi", "iro") and after it a reporting verb ("asking", "demand", "dey
        collect", "neman") before the match: "a fake INEC link asking for a form
        fee". The clause also ends at a contrast ("but", "so", "amma"), so in
        "scammers ask N10,000 but we ask only N2,000, pay here" the request
        still counts, and a denied scam word ("not a fake message asking you to
        send your BVN") does not count. A message that points to the sender's own
        agent or account anywhere ("send it to our agent", "wakilinmu") is not
        describing someone else's scam, so nothing in it is discounted this way.
        """
        if not (self.scam_words and self.reporting_verbs):
            return False
        if any(offer.search(text) for offer in self.self_offers):
            return False
        breaks = [m.end() for m in _CLAUSE_BREAK.finditer(text, 0, start)]
        clause = text[breaks[-1] if breaks else 0:start]
        cut = max((m.end() for c in self.contrasts for m in c.finditer(clause)), default=0)
        clause = clause[cut:]
        for word in self.scam_words:
            for found in word.finditer(clause):
                lead = " ".join(clause[: found.start()].split()[-DENIAL_REACH:])
                if any(neg.search(lead) for neg in self.negation_patterns):
                    continue
                rest = clause[found.end():]
                if any(verb.search(rest) for verb in self.reporting_verbs):
                    return True
        return False

    def _discounted(self, text: str, found: re.Match[str]) -> bool:
        return (self._negated(text, found.start()) or self._condemned(text, found.start(), found.end())
                or self._described(text, found.start()))

    def classify(self, text: str, extra: dict[str, int] | None = None) -> TextResult:
        """Score message text. ``extra`` adds rule points decided elsewhere."""
        folded = fold(text)
        matches: list[Match] = []
        for rule in self.rules:
            for pattern, _label in rule.patterns:
                found = next(
                    (m for m in pattern.finditer(folded) if not (rule.negatable and self._discounted(folded, m))),
                    None,
                )
                if found:
                    matches.append(Match(rule.id, rule.points, found.group(0)))
                    break
        for rule_id, points in (extra or {}).items():
            matches.append(Match(rule_id, points, ""))
        score = min(100, sum(m.points for m in matches))
        return TextResult(score, matches, self.suspicious_at, self.dangerous_at)

    def language_scores(self, text: str) -> dict[str, int]:
        folded = fold(text)
        lowered = text.lower()
        scores = {}
        for lang, markers in self.languages.items():
            points = 2 * sum(1 for p in markers.strong if p.search(folded))
            points += sum(1 for p in markers.weak if p.search(folded))
            points += min(LETTER_POINTS_CAP, 2 * sum(lowered.count(ch) for ch in markers.letters))
            scores[lang] = points
        return scores

    def detect_language(self, text: str) -> str:
        """Best-scoring language with 2+ points, else English."""
        scores = self.language_scores(text)
        best = max(scores, key=lambda lang: scores[lang], default=None)
        if best is None or scores[best] < 2:
            return DEFAULT_LANGUAGE
        return best
