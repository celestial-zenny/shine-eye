"""Backfill: score real certificate domains from the public Certificate Transparency logs.

The live hunter only sees certificates issued while it runs. This module asks
crt.sh (a public search index of the CT logs) for certificates whose names
contain INEC-related words, scores every name with the same scorer, and saves
hits with the date the certificate was first logged.

Only crt.sh is contacted. Nothing is sent to, opened on or looked up about the
domains themselves: they are only scored as strings.
"""

from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from shineeye_hunter.db import HitStore
from shineeye_hunter.scorer import FLAG_THRESHOLD, ScoreResult, score_domain

CRTSH_URL = "https://crt.sh/"
# crt.sh "%" is a wildcard. A bare "%inec%" search matches too many names and crt.sh
# times out (502, or an empty answer), so each term is a narrower piece of a likely
# fake: the brand glued to a word, a hyphen, or a lookalike spelling.
DEFAULT_TERMS = (
    "inecnig", "inec-", "-inec", "inecpvc", "inecvot", "inecportal", "inecrecruit",
    "inecadhoc", "inecelection", "inecresult", "inecgov", "inecng", "inecc",
    "1necnig", "lnecnig", "1nec-", "lnec-", "inecniger", "irevng", "irev-",
    "pvcportal", "pvc-portal", "pvcnig", "pvc-nig", "cvrnig", "cvr-inec",
)
USER_AGENT = "shineeye-backfill (defensive research)"

HttpGet = Callable[[str], str]


@dataclass(frozen=True)
class CertName:
    domain: str
    logged_at: datetime


def http_get(url: str, timeout: float = 120.0) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 - fixed https host
        return resp.read().decode("utf-8")


def query_url(term: str) -> str:
    return CRTSH_URL + "?" + urllib.parse.urlencode({"q": f"%{term}%", "output": "json"})


def _parse_time(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


class EmptyAnswer(Exception):
    """crt.sh answered with an empty or non-JSON body: usually a timeout, not "no results"."""


def parse_entries(body: str) -> Iterator[CertName]:
    """Yield one CertName per name in crt.sh JSON (name_value holds newline-separated names).

    crt.sh answers "no results" with "[]". An empty or non-JSON body means the search
    timed out, so it raises EmptyAnswer instead of looking like zero results.
    """
    if not body.strip():
        raise EmptyAnswer("empty answer (crt.sh timed out)")
    try:
        entries = json.loads(body)
    except ValueError as exc:
        raise EmptyAnswer("answer was not JSON (crt.sh error page)") from exc
    if not isinstance(entries, list):
        raise EmptyAnswer("unexpected answer")
    for entry in entries:
        logged = _parse_time(entry.get("entry_timestamp")) or _parse_time(entry.get("not_before"))
        if logged is None:
            continue
        names = f"{entry.get('common_name') or ''}\n{entry.get('name_value') or ''}"
        for name in names.split("\n"):
            name = name.strip().lower().lstrip("*.")
            if name and "." in name and " " not in name and "@" not in name:
                yield CertName(name, logged)


def collect(
    terms: Iterable[str] = DEFAULT_TERMS,
    days: int = 365,
    get: HttpGet = http_get,
    pause: float = 3.0,
    retries: int = 3,
    now: datetime | None = None,
    on_error: Callable[[str, Exception], None] | None = None,
    on_result: Callable[[str, int], None] | None = None,
) -> dict[str, datetime]:
    """Return {domain: earliest log time} for names logged in the last `days` days."""
    since = (now or datetime.now(timezone.utc)) - timedelta(days=days)
    earliest: dict[str, datetime] = {}
    for i, term in enumerate(terms):
        if i and pause:
            time.sleep(pause)
        certs = None
        for attempt in range(retries + 1):
            try:
                certs = list(parse_entries(get(query_url(term))))
                break
            except Exception as exc:  # crt.sh often answers 502/503, times out or sends nothing
                if attempt == retries:
                    if on_error:
                        on_error(term, exc)
                elif pause:
                    time.sleep(pause * (attempt + 2))
        if certs is None:
            continue
        if on_result:
            on_result(term, len(certs))
        for cert in certs:
            if cert.logged_at < since:
                continue
            domain = cert.domain
            if domain not in earliest or cert.logged_at < earliest[domain]:
                earliest[domain] = cert.logged_at
    return earliest


def score_and_save(
    names: dict[str, datetime], store: HitStore | None, min_score: int = FLAG_THRESHOLD
) -> list[tuple[ScoreResult, datetime, bool]]:
    """Score every name; save those at or above min_score. Returns (result, logged_at, new)."""
    hits = []
    for domain, logged_at in sorted(names.items(), key=lambda kv: kv[1]):
        result = score_domain(domain)
        if result.score < min_score:
            continue
        new = store.save(result, seen_at=logged_at) if store else False
        hits.append((result, logged_at, new))
    return hits
