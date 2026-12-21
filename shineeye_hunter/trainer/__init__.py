""""Spot the fake": short real-or-fake lessons for voters, ad-hoc applicants, corps members and polling staff.

The lessons live in ``data/lessons.yaml``: fabricated, reviewed, English and Pidgin first. The same file feeds
the bot's quiz, the dashboard's ``/learn`` page (through ``dashboard/lib/lessons.json``, written by
``shineeye trainer export``) and the printable kit.
"""

from __future__ import annotations

import random
import re
from dataclasses import dataclass
from pathlib import Path

LESSONS_FILE = Path(__file__).parent / "data" / "lessons.yaml"
AUDIENCES = ("voter", "adhoc_applicant", "corps_member", "polling_staff")
AUDIENCE_LABELS = {"voter": "Voters", "adhoc_applicant": "Ad-hoc staff applicants",
                   "corps_member": "Corps members", "polling_staff": "Polling staff"}
LANGUAGES = ("en", "pcm")
ROUND = 5
RESERVED_TLDS = (".example", ".test", ".invalid")
_HOST = re.compile(r"(?<![/\w.@-])((?:[a-z0-9-]+\.)+[a-z]{2,})(?=[/\s:.,;!?\")]|$)", re.IGNORECASE)


@dataclass(frozen=True)
class Lesson:
    id: str
    audience: str
    answer: str  # "real" or "fake"
    scenario: dict
    clues: tuple
    habit: dict

    def text(self, field: str, lang: str) -> str:
        value = getattr(self, field)
        return value.get(lang) or value["en"]

    def clue_texts(self, lang: str) -> list[str]:
        return [c.get(lang) or c["en"] for c in self.clues]


_URL = re.compile(r"https?://([^/\s?#:]+)", re.IGNORECASE)


def hosts_in(text: str) -> list[str]:
    """Every host name written in ``text`` (lower case): hosts of URLs, then bare names, never URL paths."""
    hosts = [m.group(1).lower().rstrip(".") for m in _URL.finditer(text)]
    bare = _URL.sub(" ", re.sub(r"https?://\S+", " ", text))
    return hosts + [m.group(1).lower().rstrip(".") for m in _HOST.finditer(bare)]


def load(path: str | Path = LESSONS_FILE) -> tuple[Lesson, ...]:
    import yaml

    data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    lessons = tuple(Lesson(str(d["id"]), d["audience"], d["answer"], dict(d["scenario"]),
                           tuple(dict(c) for c in d["clues"]), dict(d["habit"]))
                    for d in data.get("lessons") or [])
    problems = validate(lessons)
    if problems:
        raise ValueError("lessons.yaml: " + "; ".join(problems))
    return lessons


def validate(lessons) -> list[str]:
    """Problems with the lesson set; empty when it is fit to use."""
    from shineeye_hunter.official import official_domains

    official = {d.domain for d in official_domains()}
    problems, seen = [], set()
    for lesson in lessons:
        where = f"lesson {lesson.id}"
        if lesson.id in seen:
            problems.append(f"{where}: duplicate id")
        seen.add(lesson.id)
        if lesson.audience not in AUDIENCES:
            problems.append(f"{where}: unknown audience {lesson.audience!r}")
        if lesson.answer not in ("real", "fake"):
            problems.append(f"{where}: answer must be real or fake")
        if not 1 <= len(lesson.clues) <= 2:
            problems.append(f"{where}: needs 1 or 2 clues")
        for field in ("scenario", "habit"):
            for lang in LANGUAGES:
                if not str(getattr(lesson, field).get(lang) or "").strip():
                    problems.append(f"{where}: {field} has no {lang}")
        for clue in lesson.clues:
            for lang in LANGUAGES:
                if not str(clue.get(lang) or "").strip():
                    problems.append(f"{where}: a clue has no {lang}")
        for lang in LANGUAGES:
            hosts = hosts_in(lesson.scenario.get(lang, ""))
            for host in hosts:
                if lesson.answer == "real" and host not in official:
                    problems.append(f"{where}: real answer names {host}, which is not an official INEC address")
                if lesson.answer == "fake" and not host.endswith(RESERVED_TLDS):
                    # A fake may show an official name only as a trick prefix of a reserved name.
                    problems.append(f"{where}: fake answer names {host}; use .example or .test")
            if lesson.answer == "real" and not hosts:
                problems.append(f"{where}: a real answer should name the official address")
    per_audience = {a: sum(1 for l in lessons if l.audience == a) for a in AUDIENCES}
    for audience, n in per_audience.items():
        if n < ROUND:
            problems.append(f"{audience}: {n} lessons, a round needs {ROUND}")
    return problems


def pick_round(lessons, audience: str = "voter", rng: random.Random | None = None, size: int = ROUND) -> list[Lesson]:
    """``size`` lessons for one round: the audience's own, in random order, with at least one real and one fake."""
    rng = rng or random.Random()
    pool = [l for l in lessons if l.audience == audience]
    for _ in range(20):
        chosen = rng.sample(pool, min(size, len(pool)))
        if {l.answer for l in chosen} == {"real", "fake"}:
            return chosen
    return chosen


def by_id(lessons) -> dict[str, Lesson]:
    return {l.id: l for l in lessons}


def export(lessons) -> dict:
    """What the dashboard's /learn page bundles (see ``shineeye trainer export``)."""
    return {"audiences": [{"key": a, "label": AUDIENCE_LABELS[a]} for a in AUDIENCES],
            "lessons": [{"id": l.id, "audience": l.audience, "answer": l.answer, "scenario": l.scenario,
                         "clues": list(l.clues), "habit": l.habit} for l in lessons]}
