""""Spot the fake" in the chat: "quiz" starts a 5-question round, "1"/"2" or a button answers.

The only thing kept about a player is one row under their keyed hash, holding the round's lesson ids,
how far they are and their score. It is deleted when the round ends, and after 24 hours in any case.
Everything else is a count with no sender: rounds started and finished per audience, answers and right
answers per lesson.
"""

from __future__ import annotations

import random
import re

from shineeye_hunter import trainer

# "quiz", "/quiz", "quiz staff", "quiz corps", "quiz applicant", "quiz voter".
_START = re.compile(r"^\s*/?quiz(?:@\w+)?(?:\s+(\w+))?\s*$", re.IGNORECASE)
AUDIENCE_WORDS = {"voter": "voter", "voters": "voter", "applicant": "adhoc_applicant", "applicants": "adhoc_applicant",
                  "adhoc": "adhoc_applicant", "corps": "corps_member", "corper": "corps_member", "nysc": "corps_member",
                  "staff": "polling_staff", "polling": "polling_staff", "officer": "polling_staff"}
BUTTONS = (("quiz:real", "1 Real"), ("quiz:fake", "2 Fake"))
_ANSWERS = {"1": "real", "real": "real", "quiz:real": "real", "1 real": "real",
            "2": "fake", "fake": "fake", "quiz:fake": "fake", "2 fake": "fake"}


def start_audience(text: str) -> str | None:
    """The audience a "quiz ..." message asks for ("voter" by default); None if it isn't a quiz start."""
    m = _START.match(text or "")
    if not m:
        return None
    return AUDIENCE_WORDS.get((m.group(1) or "voter").lower(), "voter")


def parse_answer(text: str) -> str | None:
    return _ANSWERS.get(" ".join((text or "").lower().replace("️", "").split()).strip(" .!"))


class Quiz:
    def __init__(self, store, translations, lessons=None, rng: random.Random | None = None) -> None:
        self.store = store
        self.t = translations
        self.lessons = lessons if lessons is not None else trainer.load()
        self.by_id = trainer.by_id(self.lessons)
        self.rng = rng or random.Random()

    def _lang(self, language: str) -> str:
        return "pcm" if language == "pcm" else "en"

    def question(self, lesson, n: int, total: int, language: str) -> str:
        lang = self._lang(language)
        return (f"*{self.t.message(language, 'quiz_question', n=n, total=total)}*\n\n"
                f"“{lesson.text('scenario', lang)}”\n\n{self.t.message(language, 'quiz_prompt')}")

    def start(self, who: str, audience: str, language: str) -> tuple[str, str]:
        """(text, lesson id) of the first question of a new round."""
        chosen = trainer.pick_round(self.lessons, audience, self.rng)
        self.store.quiz_start(who, audience, [l.id for l in chosen])
        return self.question(chosen[0], 1, len(chosen), language), chosen[0].id

    def answer(self, who: str, state: dict, given: str, language: str) -> tuple[str, str | None]:
        """(feedback plus the next question or the final score, next lesson id or None when the round is over)."""
        lang = self._lang(language)
        items = [i for i in state["items"] if i in self.by_id]
        position = state["position"]
        if not items or position >= len(items):
            self.store.quiz_end(who)
            return self.t.message(language, "quiz_done", score=state["score"], total=len(items)), None
        lesson = self.by_id[items[position]]
        right = given == lesson.answer
        self.store.quiz_count("answered", lesson.id)
        if right:
            self.store.quiz_count("correct", lesson.id)
        score = state["score"] + (1 if right else 0)
        word = self.t.message(language, f"quiz_{lesson.answer}")
        lines = [self.t.message(language, "quiz_right" if right else "quiz_wrong", answer=word)]
        lines += [f"• {c}" for c in lesson.clue_texts(lang)]
        lines.append(f"💡 {self.t.message(language, 'quiz_habit')}: {lesson.text('habit', lang)}")
        feedback = "\n".join(lines)
        position += 1
        if position >= len(items):
            self.store.quiz_end(who)
            self.store.quiz_count("finished", state["audience"])
            return f"{feedback}\n\n{self.t.message(language, 'quiz_done', score=score, total=len(items))}", None
        self.store.quiz_advance(who, position, score)
        nxt = self.by_id[items[position]]
        return f"{feedback}\n\n{self.question(nxt, position + 1, len(items), language)}", nxt.id


def publishable(counts, k: int = 10) -> list[dict]:
    """Per lesson: answers (None under k) and the share right, rounded to the nearest 10% (None under k)."""
    answered = {key: n for kind, key, n in counts if kind == "answered"}
    correct = {key: n for kind, key, n in counts if kind == "correct"}
    rows = []
    for lesson_id, n in sorted(answered.items()):
        if n >= k:
            rows.append({"lesson_id": lesson_id, "answered": n,
                         "percent_right": int(round(100 * correct.get(lesson_id, 0) / n / 10) * 10)})
        else:
            rows.append({"lesson_id": lesson_id, "answered": None, "percent_right": None})
    return rows


def checked(rows) -> list[dict]:
    """Rows read back from trainer.json, checked again: known lessons, 10 or more answers, whole tens of percent."""
    known = {l.id for l in trainer.load()}
    out = []
    for r in rows if isinstance(rows, list) else []:
        if not isinstance(r, dict) or r.get("lesson_id") not in known:
            continue
        n, pct = r.get("answered"), r.get("percent_right")
        ok = (isinstance(n, int) and n >= 10 and isinstance(pct, int) and 0 <= pct <= 100 and pct % 10 == 0)
        out.append({"lesson_id": r["lesson_id"], "answered": n if ok else None, "percent_right": pct if ok else None})
    return out


def read(path) -> list[dict]:
    import json
    from pathlib import Path

    try:
        data = json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return []
    return checked(data.get("rows", []) if isinstance(data, dict) else [])
