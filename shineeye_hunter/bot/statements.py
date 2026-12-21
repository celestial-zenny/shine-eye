"""Did INEC really say this? Compare a forwarded message with INEC's own press releases.

Fake INEC statements spread every election: screenshots of "INEC postpones the
election" or "PVC collection extended", often with changed dates or a fee
added. INEC posts its press releases at https://inecnigeria.org/press, so the
bot keeps a copy of them and compares a message that claims to be an INEC
announcement with that copy.

Only INEC's public website is read (the press index and the release pages
it links to), a few pages at a time and slowly. The CVR portal, IReV and other
live INEC systems are never opened.

The check gives one of four answers:

- matched: the message covers the same thing as a release and every date, time
  and naira amount in it is in that release.
- changed: it covers the same thing as a release, but a date, time or amount in
  it is not in the release. Fakes are often a real notice with a new date or
  a fee added.
- related: a release covers a similar topic, but the match is too loose to say
  it is the same.
- not_found: nothing like it in the releases we have. That does not prove it is
  fake (it may be very new, or come from a briefing rather than a release),
  and the reply says so.

The check runs on English and Pidgin messages only: comparing a Hausa or
Yoruba message with English releases word by word would call real news
"not found".
"""

from __future__ import annotations

import json
import logging
import re
import threading
import time
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta, timezone
from html import unescape
from html.parser import HTMLParser
from pathlib import Path
from typing import Callable

from shineeye_hunter.bot.classifier import fold

log = logging.getLogger(__name__)

BUNDLED = Path(__file__).parent / "data" / "inec_statements.json"
PRESS_INDEX = "https://inecnigeria.org/press"
PRESS_ROOT = "https://inecnigeria.org"
USER_AGENT = "ShineEye-statement-checker/0.1 (+https://github.com/celestial-zenny/shine-eye)"
CHECK_LANGUAGES = ("en", "pcm")

MATCH_AT = 0.6    # topic score for "matched" (with no changed detail)
RELATED_AT = 0.4  # topic score for "related" or "changed"
MIN_WORDS = 4     # content words a message needs before it is compared
MIN_TEXT_WORDS = 8  # fewer words of text ("Attached Official Document (PDF) Download") = picture or PDF only
BODY_WORDS = 400  # words of a release used for the comparison (long candidate lists would match anything)

MONTHS = {
    "january": 1, "jan": 1, "february": 2, "feb": 2, "march": 3, "mar": 3, "april": 4, "apr": 4,
    "may": 5, "june": 6, "jun": 6, "july": 7, "jul": 7, "august": 8, "aug": 8,
    "september": 9, "sept": 9, "sep": 9, "october": 10, "oct": 10, "november": 11, "nov": 11,
    "december": 12, "dec": 12,
}
_MONTH = r"(january|february|march|april|may|june|july|august|september|october|november|december|" \
         r"jan|feb|mar|apr|jun|jul|aug|sept|sep|oct|nov|dec)\b"
_ORD = r"(?:st|nd|rd|th)?"
_DAY_MONTH = re.compile(rf"\b(\d{{1,2}}){_ORD}\s*(?:of\s+)?{_MONTH}")
_MONTH_DAY = re.compile(rf"\b{_MONTH}\.?\s+(\d{{1,2}}){_ORD}\b")
_NUMERIC_DATE = re.compile(r"\b(\d{1,2})[/.-](\d{1,2})[/.-](\d{2,4})\b")
_ORDINAL_DAY = re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)\b")
_TIME = re.compile(r"\b(\d{1,2})(?:[:.](\d{2}))?\s*(am|pm|a\.m\.|p\.m\.)")
_MONEY = re.compile(r"(?:₦|\bngn\s?|\bn(?=\d))\s?(\d[\d,]*(?:\.\d+)?)|\b(\d[\d,]*)\s?(?:naira|k\s+naira)\b")
_WORD = re.compile(r"[a-z0-9]+")

# Words that every election message shares: they say nothing about which release it is.
STOPWORDS = set("""
a about above after again against all also am an and any are as at be been before being below between both
but by can could did do does doing down during each few for from further had has have having he her here
hers him his how i if in into is it its itself just me more most my no nor not now of off on once only or
other our out over own same she should so some such than that the their them then there these they this
those through to too under until up very was we were what when where which while who whom why will with
would you your yours yourself shall may must per via upon
inec independent national electoral commission commissions nigeria nigerian nigerians federal republic
election elections electoral general public people citizens voter voters vote voting polling unit units
state states press release releases statement statements notice said says say announce announced
announces announcement hereby please kindly inform informs informed note dear all everyone news update
breaking urgent latest today tomorrow yesterday new full read remarks chairman prof professor
dey di na wey una make go don abeg dem una wetin
january february march april june july august september october november december
monday tuesday wednesday thursday friday saturday sunday
""".split())

# A message is checked only when it names INEC and reads like something INEC said. A formal cue
# (press release, postponed, extended ...) means a "not found" answer is a warning; a softer one
# (says, clarifies ...) only gets the note that we could not find it.
_INEC = re.compile(r"\b(inec|independent national electoral commission|electoral commission)\b")
_FORMAL = re.compile(
    r"\b(press release|press statement|public notice|official notice|notice|announce\w*|postpone\w*|"
    r"suspend\w*|suspension|extend\w*|extension|shift\w*|reschedul\w*|cancel\w*|deadline|hereby|"
    r"direct(s|ed)|has (decided|resolved|approved|fixed)|sets|fix(es|ed))\b"
)
_SOFT = re.compile(
    r"\b(statement|says|said|clarif\w*|issued|disclaim\w*|warn(s|ed)?|urge[sd]?|debunk\w*|"
    r"according to inec|the commission (has|will|is))\b"
)
LONG_MESSAGE = 15  # content words: a long message about INEC is compared even without a cue


def statement_cue(text: str) -> str | None:
    """"formal", "soft" or None: how strongly ``text`` presents itself as something INEC said."""
    folded = fold(text)
    if not _INEC.search(folded):
        return None
    if _FORMAL.search(folded):
        return "formal"
    if _SOFT.search(folded) or len(content_words(text)) >= LONG_MESSAGE:
        return "soft"
    return None


def looks_like_statement(text: str) -> bool:
    """True if ``text`` names INEC and reads like something INEC said."""
    return statement_cue(text) is not None


@dataclass
class Statement:
    title: str
    url: str
    date: str = ""      # YYYY-MM-DD as shown on INEC's press page; "" when the page gives none
    text: str = ""      # the release's words, as published
    source: str = "inecnigeria.org/press"


@dataclass
class StatementCheck:
    status: str  # matched, changed, related or not_found
    statement: Statement | None = None
    topic: float = 0.0
    changed: list[str] = field(default_factory=list)  # details in the message that the release does not have
    checked_to: str = ""  # day the press page was last read (or the newest release date)
    formal: bool = False  # the message presents itself as a formal INEC announcement

    def as_dict(self) -> dict:
        return {
            "status": self.status,
            "title": self.statement.title if self.statement else None,
            "url": self.statement.url if self.statement else None,
            "date": self.statement.date if self.statement else None,
            "topic": round(self.topic, 2),
            "changed": self.changed,
            "checked_to": self.checked_to,
            "formal": self.formal,
        }


# ---- comparing ----------------------------------------------------------------------------------

def _stem(word: str) -> str:
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 4 and word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


def content_words(text: str, limit: int | None = None) -> set[str]:
    words = _WORD.findall(fold(text))
    if limit is not None:
        words = words[:limit]
    return {_stem(w) for w in words if len(w) > 2 and not w.isdigit() and w not in STOPWORDS}


def _money(value: str) -> str:
    amount = value.replace(",", "")
    try:
        return f"₦{float(amount):,.0f}"
    except ValueError:
        return f"₦{amount}"


def details(text: str) -> dict[str, set]:
    """Dates (day, month), times (hour, minute) and naira amounts named in ``text``."""
    folded = fold(text).replace("₦", " ₦")
    dates: set[tuple[int, int]] = set()
    for day, month in _DAY_MONTH.findall(folded):
        dates.add((int(day), MONTHS[month]))
    for month, day in _MONTH_DAY.findall(folded):
        dates.add((int(day), MONTHS[month]))
    for day, month, _ in _NUMERIC_DATE.findall(folded):
        if 1 <= int(month) <= 12:
            dates.add((int(day), int(month)))
    dates = {(d, m) for d, m in dates if 1 <= d <= 31}
    times = set()
    for hour, minute, half in _TIME.findall(folded):
        h = int(hour) % 12 + (12 if half.startswith("p") else 0)
        times.add((h, int(minute or 0)))
    money = {_money(a or b) for a, b in _MONEY.findall(folded) if (a or b).strip(",")}
    return {
        "dates": dates,
        "days": {int(d) for d in _ORDINAL_DAY.findall(folded)},  # "7th to 13th December": the 7th has no month
        "months": {MONTHS[m] for m in re.findall(rf"\b{_MONTH}", folded)},
        "times": times,
        "money": money,
    }


def _describe_date(day: int, month: int) -> str:
    return f"{day} {date(2000, month, 1):%B}"


def changed_details(message: str, statement: Statement, screenshot: bool = False,
                    today: date | None = None) -> list[str]:
    """Dates, times and amounts in ``message`` that ``statement`` does not contain.

    ``screenshot``: the text was read from a picture of a phone screen, which also shows the clock,
    message times and "today"/"yesterday" date chips. Times and the last two days' dates are then
    left out, so the phone's own clock never reads as a changed detail.
    """
    said = details(message)
    if screenshot:
        # The phone shows Nigerian time (WAT, UTC+1), the server runs on UTC: between midnight and
        # 01:00 WAT the phone is already on the next day. Count both calendars as "recent".
        if today is None:
            now = datetime.now(timezone.utc)
            days = {now.date(), (now + timedelta(hours=1)).date()}
        else:
            days = {today}
        recent = {(d.day, d.month) for t in days for d in (t, date.fromordinal(t.toordinal() - 1))}
        said["dates"] -= recent
        said["times"] = set()
    real = details(f"{statement.title}\n{statement.text}")
    if statement.date:
        published = date.fromisoformat(statement.date)
        real["dates"].add((published.day, published.month))
    out = []
    for day, month in sorted(said["dates"], key=lambda d: (d[1], d[0])):
        in_range = day in real["days"] and month in real["months"]
        if (day, month) not in real["dates"] and not in_range:
            out.append(_describe_date(day, month))
    for hour, minute in sorted(said["times"]):
        if (hour, minute) not in real["times"]:
            out.append(f"{(hour - 1) % 12 + 1}:{minute:02d}{'pm' if hour >= 12 else 'am'}")
    out += sorted(said["money"] - real["money"])
    return out


def topic_score(message_words: set[str], statement: Statement) -> float:
    """Share of the message's words found in the release, or of the release title's words found in the
    message, whichever is higher."""
    if not message_words:
        return 0.0
    body = content_words(f"{statement.title}\n{statement.text}", limit=BODY_WORDS)
    title = content_words(statement.title)
    # With one or two words the overlap is luck, so only the title counts.
    overlap = len(message_words & body) / len(message_words) if len(message_words) >= 3 else 0.0
    title_cover = len(title & message_words) / len(title) if len(title) >= 3 else 0.0
    return max(overlap, title_cover)


class StatementLibrary:
    """INEC press releases: the copy bundled with ShineEye, refreshed from inecnigeria.org at runtime."""

    def __init__(self, statements: list[Statement] | None = None, fetched_at: str = "") -> None:
        self._lock = threading.Lock()
        self.statements: list[Statement] = list(statements or [])
        self.fetched_at = fetched_at

    # -- storage
    @classmethod
    def load(cls, *paths: str | Path) -> "StatementLibrary":
        """Releases from the JSON files in ``paths`` that exist; a later file wins for the same URL."""
        by_url: dict[str, Statement] = {}
        fetched_at = ""
        for path in paths or (BUNDLED,):
            path = Path(path)
            if not path.exists():
                continue
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                log.warning("statements file %s not read: %s", path.name, type(exc).__name__)
                continue
            fetched_at = max(fetched_at, str(data.get("fetched_at") or ""))
            for row in data.get("statements") or []:
                if row.get("title") and row.get("url"):
                    by_url[row["url"]] = Statement(**{k: row.get(k, "") for k in Statement.__dataclass_fields__})
        return cls(sorted(by_url.values(), key=lambda s: s.date, reverse=True), fetched_at)

    def save(self, path: str | Path) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with self._lock:
            data = {"source": PRESS_INDEX, "fetched_at": self.fetched_at,
                    "statements": [asdict(s) for s in self.statements]}
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        tmp.replace(path)

    def replace(self, statements: list[Statement], fetched_at: str) -> None:
        with self._lock:
            self.statements = sorted(statements, key=lambda s: s.date, reverse=True)
            self.fetched_at = fetched_at

    @property
    def newest(self) -> str:
        dated = [s.date for s in self.statements if s.date]
        return max(dated) if dated else ""

    # -- checking
    def check(self, text: str, screenshot: bool = False) -> StatementCheck | None:
        """Compare ``text`` with the releases; None when it does not claim to be an INEC announcement,
        is too short to compare, or there are no releases. ``screenshot``: ``text`` was read from a
        picture (see ``changed_details``)."""
        if not self.statements:
            return None
        cue = statement_cue(text)
        if cue is None:
            return None
        words = content_words(text)
        # A short formal claim ("INEC postpones election") is still checked; a short soft one is not.
        if not words or (cue == "soft" and len(words) < MIN_WORDS):
            return None
        with self._lock:
            statements = list(self.statements)
        best, score = None, 0.0
        for statement in statements:
            s = topic_score(words, statement)
            if s > score:
                best, score = statement, s
        formal = cue == "formal"
        checked_to = self.fetched_at[:10] if self.fetched_at else self.newest  # the day we last read the press page
        if best is None or score < RELATED_AT:
            return StatementCheck("not_found", topic=score, checked_to=checked_to, formal=formal)
        if len(content_words(best.text)) < MIN_TEXT_WORDS:
            # Published as a picture or a PDF: only the title could be compared, so the details can't be checked.
            return StatementCheck("related", best, score, [], checked_to, formal)
        changed = changed_details(text, best, screenshot=screenshot)
        if changed:
            return StatementCheck("changed", best, score, changed, checked_to, formal)
        status = "matched" if score >= MATCH_AT else "related"
        return StatementCheck(status, best, score, [], checked_to, formal)


def describe(statement: Statement, max_title: int = 90) -> str:
    """“TITLE” (6 December 2026), for a reply."""
    title = statement.title if len(statement.title) <= max_title else statement.title[:max_title - 1].rstrip() + "…"
    if statement.date:
        day = date.fromisoformat(statement.date)
        return f"“{title}” ({day.day} {day:%B %Y})"
    return f"“{title}”"


def describe_day(day: str) -> str:
    if not day:
        return "today"
    d = date.fromisoformat(day)
    return f"{d.day} {d:%B %Y}"


# ---- reading inecnigeria.org/press ----------------------------------------------------------------

class _Text(HTMLParser):
    """Visible text of a page, one line per block, with the h1 and press-card fields picked out."""

    BLOCKS = {"p", "div", "li", "h1", "h2", "h3", "h4", "br", "tr", "section", "article", "span", "a"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.lines: list[str] = []
        self._buf: list[str] = []
        self._skip = 0
        self.h1 = ""
        self._in_h1 = False

    def _flush(self) -> None:
        line = " ".join("".join(self._buf).split())
        if line:
            self.lines.append(line)
        self._buf = []

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript", "svg"):
            self._skip += 1
        if tag in self.BLOCKS:
            self._flush()
        if tag == "h1":
            self._in_h1 = True

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript", "svg"):
            self._skip = max(0, self._skip - 1)
        if tag in self.BLOCKS:
            if tag == "h1" and self._in_h1:
                self.h1 = " ".join("".join(self._buf).split())
                self._in_h1 = False
            self._flush()

    def handle_data(self, data):
        if not self._skip:
            self._buf.append(data)


_CARD = re.compile(r"<article\b.*?</article>", re.S | re.I)
_SLUG = re.compile(r'href="(/press/[a-z0-9][a-z0-9-]{0,200})"')
_CARD_DATE = re.compile(r"\b(January|February|March|April|May|June|July|August|September|October|"
                        r"November|December) (\d{1,2}), (\d{4})\b")
_H3 = re.compile(r"<h3\b[^>]*>(.*?)</h3>", re.S | re.I)


def parse_index(html: str) -> list[tuple[str, str, str]]:
    """(path, title, YYYY-MM-DD or "") for each release card on the press index."""
    rows, seen = [], set()
    for card in _CARD.findall(html):
        slug = _SLUG.search(card)
        heading = _H3.search(card)
        if not slug or not heading or slug.group(1) in seen:
            continue
        seen.add(slug.group(1))
        title = " ".join(unescape(re.sub(r"<[^>]+>", " ", heading.group(1))).split())
        found = _CARD_DATE.search(re.sub(r"<[^>]+>", " ", card))
        day = ""
        if found:
            day = datetime.strptime(" ".join(found.groups()), "%B %d %Y").date().isoformat()
        rows.append((slug.group(1), title, day))
    return rows


def parse_release(html: str) -> tuple[str, str]:
    """(title, text) of one release page: the lines between its heading and "Return to Home"."""
    parser = _Text()
    parser.feed(html)
    lines = parser.lines
    title = parser.h1
    start = lines.index(title) + 1 if title in lines else 0
    end = len(lines)
    for marker in ("Return to Home", "Recent Press Releases"):
        if marker in lines[start:]:
            end = min(end, lines.index(marker, start))
    return title, "\n".join(lines[start:end]).strip()


Fetch = Callable[[str], str]


def http_fetch(timeout: float = 20.0) -> Fetch:
    import httpx

    client = httpx.Client(timeout=timeout, headers={"User-Agent": USER_AGENT}, follow_redirects=False)

    def get(url: str) -> str:
        if not url.startswith(PRESS_ROOT + "/press"):
            raise ValueError("only inecnigeria.org/press pages are read")
        resp = client.get(url)
        resp.raise_for_status()
        return resp.text

    return get


def fetch_statements(get: Fetch, known: StatementLibrary | None = None, max_pages: int = 40,
                     delay: float = 2.0, sleep=time.sleep) -> list[Statement]:
    """Read the press index and each release on it that ``known`` does not have yet.

    Releases already in ``known`` keep their stored text, so a refresh reads one page plus the new ones.
    At most ``max_pages`` release pages are read, ``delay`` seconds apart.
    """
    have = {s.url: s for s in (known.statements if known else [])}
    out: list[Statement] = []
    read = 0
    for path, title, day in parse_index(get(PRESS_INDEX)):
        url = PRESS_ROOT + path
        if url in have:
            old = have[url]
            out.append(Statement(old.title or title, url, day or old.date, old.text, old.source))
            continue
        text = ""
        if read < max_pages:
            sleep(delay)
            try:
                page_title, text = parse_release(get(url))
                title = page_title or title
            except Exception as exc:  # keep the title from the index
                log.info("press release page not read: %s", type(exc).__name__)
            read += 1
        out.append(Statement(title, url, day, text))
    return out


def refresh(library: StatementLibrary, path: str | Path, get: Fetch | None = None, **kwargs) -> int:
    """Fetch the releases into ``library`` and save them to ``path``. Returns how many there are."""
    statements = fetch_statements(get or http_fetch(), library, **kwargs)
    if not statements:
        raise RuntimeError("the press index listed no releases")
    library.replace(statements, datetime.now(timezone.utc).isoformat(timespec="seconds"))
    library.save(path)
    return len(statements)


def start_refresher(library: StatementLibrary, path: str | Path, every_hours: float) -> threading.Thread | None:
    """Refresh in the background now and then every ``every_hours``; None when ``every_hours`` is 0."""
    if every_hours <= 0:
        return None

    def run() -> None:
        while True:
            try:
                count = refresh(library, path)
                log.info("INEC press releases refreshed: %d", count)
            except Exception as exc:
                log.warning("INEC press releases not refreshed: %s", type(exc).__name__)
            time.sleep(every_hours * 3600)

    thread = threading.Thread(target=run, name="inec-statements", daemon=True)
    thread.start()
    return thread
