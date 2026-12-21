"""Turn one chat message into a verdict: SAFE, SUSPICIOUS, DANGEROUS or NO_SIGNS.

Steps, in order:

1. Extract up to three links.
2. A link on the official registry is SAFE and is never scanned (we do not
   probe live INEC systems).
3. Every other link gets the domain score, then a page scan (cached by URL
   hash for 6 hours). Link risk is the scan's risk score, or the domain score
   when no scan ran. 70+ is dangerous, 40+ suspicious, as in ``shineeye scan``.
4. The text is classified with the rules in ``data/scam_rules.yaml``; a
   message that names INEC but links elsewhere gets extra points.
5. A message that presents itself as an INEC announcement is compared with
   INEC's press releases (``statements.py``). A changed date or added fee, or a
   formal "INEC announces ..." that no release matches, is SUSPICIOUS.
6. The verdict is the worst of the link, text and statement levels. SAFE needs
   at least one link, every link official and no text warning. MATCHES_INEC
   needs a matching release and no warning. With no warning otherwise the
   answer is NO_SIGNS: we found nothing, but cannot vouch for it.
"""

from __future__ import annotations

import ipaddress
import logging
import socket
import threading
from dataclasses import dataclass, field
from typing import Callable

from shineeye_hunter.bot.classifier import Classifier, TextResult
from shineeye_hunter.bot.registry import OfficialLink, Registry
from shineeye_hunter.bot.statements import CHECK_LANGUAGES, StatementCheck, StatementLibrary, describe, describe_day
from shineeye_hunter.bot.store import BotStore
from shineeye_hunter.bot.urls import defang, extract_urls, host_of
from shineeye_hunter.scorer import is_whitelisted, score_domain

log = logging.getLogger(__name__)

DANGEROUS_AT = 70
SUSPICIOUS_AT = 40
CLONE_REASON_AT = 40
VERDICTS = {0: "NO_SIGNS", 1: "SUSPICIOUS", 2: "DANGEROUS"}

# A scanner takes a URL and returns a summary dict (see summarize_scan), or
# raises ScanUnavailable.
Scanner = Callable[[str], dict]


class ScanUnavailable(RuntimeError):
    pass


@dataclass
class LinkCheck:
    url: str
    host: str
    official: OfficialLink | None = None
    domain_score: int = 0
    domain_reasons: list[str] = field(default_factory=list)
    scan: dict | None = None
    note: str | None = None

    @property
    def risk(self) -> int:
        if self.official:
            return 0
        if self.scan is not None:
            return max(self.domain_score, int(self.scan["risk_score"]))
        return self.domain_score

    @property
    def level(self) -> int:
        if self.risk >= DANGEROUS_AT:
            return 2
        if self.risk >= SUSPICIOUS_AT:
            return 1
        return 0

    def as_dict(self) -> dict:
        return {
            "url": self.url,
            "host": self.host,
            "official": self.official.name if self.official else None,
            "domain_score": self.domain_score,
            "domain_reasons": self.domain_reasons,
            "scan": self.scan,
            "risk": self.risk,
            "note": self.note,
        }


@dataclass
class Verdict:
    verdict: str
    language: str
    reasons: list[tuple[str, dict]]  # (translation key, placeholders), most important first
    links: list[LinkCheck]
    text: TextResult
    statement: StatementCheck | None = None

    def as_dict(self) -> dict:
        return {
            "statement": self.statement.as_dict() if self.statement else None,
            "verdict": self.verdict,
            "language": self.language,
            "reasons": [key for key, _ in self.reasons],
            "text_score": self.text.score,
            "text_matches": [{"rule": m.rule, "points": m.points, "matched": m.matched} for m in self.text.matches],
            "links": [link.as_dict() for link in self.links],
        }


def summarize_scan(result) -> dict:
    """The parts of a ScanResult the bot needs; no URL is kept."""
    asks_for: list[str] = []
    for reason in result.clone.reasons:
        if " asks for " in reason:
            asks_for = [f.strip() for f in reason.split(" asks for ", 1)[1].split(",")]
    return {
        "risk_score": result.risk_score,
        "domain_score": result.domain_score,
        "clone_score": result.clone.clone_score,
        "final_host": host_of(result.final_url),
        "asks_for": asks_for,
        "clone_reasons": result.clone.reasons,
    }


def is_public_host(host: str, resolve=socket.getaddrinfo) -> bool:
    """True if every address ``host`` resolves to is a public one.

    Stops a forwarded link such as http://127.0.0.1:8000 or a cloud metadata
    address from making our server load its own internal pages.
    """
    try:
        infos = resolve(host, None)
    except (OSError, UnicodeError):
        return False
    addresses = {info[4][0] for info in infos}
    if not addresses:
        return False
    for addr in addresses:
        ip = ipaddress.ip_address(addr.split("%", 1)[0])
        if not ip.is_global or ip.is_multicast:
            return False
    return True


class PageScanner:
    """Runs ``shineeye scan`` for the bot, a few pages at a time."""

    def __init__(self, embedder: str = "clip", references=None, timeout: float | None = None,
                 max_concurrent: int = 2, resolve=socket.getaddrinfo, egress_allow=None) -> None:
        self.embedder_kind = embedder
        self.references = references
        self.timeout = timeout
        self.resolve = resolve
        # Which resolved addresses the browser may connect to (default: public ones).
        # Tests narrow it to the fixture server; production never sets it.
        self.egress_allow = egress_allow
        self._embedder = None
        self._lock = threading.Lock()
        self._slots = threading.BoundedSemaphore(max(1, max_concurrent))

    def _get_embedder(self):
        with self._lock:
            if self._embedder is None:
                from shineeye_hunter.clone.embedding import get_embedder

                self._embedder = get_embedder(self.embedder_kind)
            return self._embedder

    def _egress(self):
        if self.egress_allow is None:
            return None  # capture() makes a default guard: public addresses only
        from shineeye_hunter.clone.egress import EgressGuard

        return EgressGuard(allow=self.egress_allow)

    def __call__(self, url: str) -> dict:
        if not url.lower().startswith(("http://", "https://")):
            raise ScanUnavailable("only http(s) links are scanned")
        if not is_public_host(host_of(url), self.resolve):
            raise ScanUnavailable("host does not resolve to a public address")
        try:
            from shineeye_hunter.clone import DEFAULT_REFERENCES, DEFAULT_TIMEOUT, CaptureError, scan_url
        except ImportError as exc:
            raise ScanUnavailable(f"page scanning not installed ({exc.name} missing)") from exc
        with self._slots:
            try:
                result = scan_url(
                    url,
                    references=self.references or DEFAULT_REFERENCES,
                    embedder=self._get_embedder(),
                    timeout=self.timeout or DEFAULT_TIMEOUT,
                    public_only=True,  # redirects and sub-resources may not reach private addresses
                    egress=self._egress(),
                )
            except (CaptureError, ValueError) as exc:
                raise ScanUnavailable(f"scan failed: {exc}") from exc
        return summarize_scan(result)


class RemoteScanner:
    """Sends scans to a separate `shineeye scanner` service (SHINEEYE_SCANNER_URL).

    The bot then never opens a suspect page itself, so a page that escaped the browser would find
    none of the bot's secrets. The public-address check still runs here first, and again in the
    scanner before and during the page load.
    """

    def __init__(self, base_url: str, timeout: float = 90.0, http=None, resolve=socket.getaddrinfo) -> None:
        self.url = base_url.rstrip("/") + "/scan"
        self.timeout = timeout
        self.http = http
        self.resolve = resolve

    def __call__(self, url: str) -> dict:
        if not url.lower().startswith(("http://", "https://")):
            raise ScanUnavailable("only http(s) links are scanned")
        if not is_public_host(host_of(url), self.resolve):
            raise ScanUnavailable("host does not resolve to a public address")
        import httpx

        client = self.http or httpx.Client(timeout=self.timeout)
        try:
            resp = client.post(self.url, json={"url": url})
        except httpx.HTTPError as exc:
            raise ScanUnavailable(f"scanner service unreachable ({type(exc).__name__})") from exc
        finally:
            if self.http is None:
                client.close()
        if resp.status_code == 422:
            detail = resp.json().get("detail") if resp.headers.get("content-type", "").startswith("application/json") else None
            raise ScanUnavailable(detail if isinstance(detail, str) else "scan refused by the scanner service")
        if resp.status_code != 200:
            raise ScanUnavailable(f"scanner service error (HTTP {resp.status_code})")
        summary = resp.json().get("summary")
        if not isinstance(summary, dict):
            raise ScanUnavailable("scanner service sent no summary")
        return summary


class Checker:
    def __init__(
        self,
        classifier: Classifier | None = None,
        registry: Registry | None = None,
        scanner: Scanner | None = None,
        store: BotStore | None = None,
        statements: StatementLibrary | None = None,
    ) -> None:
        self.classifier = classifier or Classifier()
        self.registry = registry or Registry()
        self.scanner = scanner
        self.store = store
        self.statements = statements  # INEC press releases; None = no statement check

    def check_link(self, url: str) -> LinkCheck:
        host = host_of(url)
        link = LinkCheck(url, host)
        known = self.registry.lookup(host)
        link.official = known if known is not None and known.safe else None
        if link.official:
            return link
        domain = score_domain(host)
        link.domain_score, link.domain_reasons = domain.score, domain.reasons
        if known is not None:
            # INEC's own email or newsletter domain: never opened, never flagged, but not SAFE either.
            link.note = f"INEC {known.kind} domain; not scanned"
            return link
        if is_whitelisted(host):
            # An INEC domain we could not confirm (e.g. inec.gov.ng): not SAFE, but never opened either,
            # because we do not probe live INEC systems.
            link.note = "INEC domain not on the official registry; not scanned"
            return link
        if self.scanner is None:
            link.note = "page scan disabled"
            return link
        cached = self.store.get_scan(url) if self.store else None
        if cached is not None:
            link.scan, link.note = cached, "scan from cache"
            return link
        try:
            link.scan = self.scanner(url)
        except ScanUnavailable as exc:
            link.note = str(exc)
            log.info("page scan skipped")  # no URL in logs: it came from a user's message
            return link
        if self.store:
            self.store.put_scan(url, link.scan)
        return link

    def check(self, text: str, screenshot: bool = False) -> Verdict:
        """``screenshot``: ``text`` was read from a picture (the statement check then ignores the
        phone's clock and date chips)."""
        links = [self.check_link(url) for url in extract_urls(text)]
        unofficial = [link for link in links if not link.official]

        text_result = self.classifier.classify(text)
        if "claims_inec" in text_result.rules and unofficial:
            text_result = self.classifier.classify(
                text, {"unofficial_link": self.classifier.unofficial_link_points}
            )

        ranked: list[tuple[int, str, dict]] = []  # (priority, key, params)
        for link in unofficial:
            domain = {"domain": defang(link.host)}
            if link.domain_score == 100 and any("known malicious" in r for r in link.domain_reasons):
                ranked.append((100, "known_bad", domain))
            elif link.domain_score >= SUSPICIOUS_AT:
                ranked.append((90, "lookalike_domain", domain))
            if link.scan and link.level:
                if link.scan.get("asks_for"):
                    ranked.append((85, "asks_personal_data", {"fields": ", ".join(link.scan["asks_for"])}))
                if link.scan.get("clone_score", 0) >= CLONE_REASON_AT:
                    ranked.append((80, "clone_page", {}))
        for match in text_result.matches:
            if match.points:
                ranked.append((match.points, match.rule, {}))

        language = self.classifier.detect_language(text)
        statement = self.statements.check(text, screenshot) if self.statements and language in CHECK_LANGUAGES else None
        statement_level, info = 0, []  # info: shown only when nothing else is wrong
        if statement is not None:
            release = {"release": describe(statement.statement), "url": statement.statement.url} \
                if statement.statement else {}
            if statement.status == "changed":
                statement_level = 1
                ranked.append((95, "statement_changed", {**release, "details": ", ".join(statement.changed)}))
            elif statement.status == "not_found":
                day = {"day": describe_day(statement.checked_to)}
                if statement.formal:
                    statement_level = 1
                    ranked.append((75, "statement_not_found", day))
                else:
                    info.append(("statement_unconfirmed", day))
            elif statement.status == "related":
                ranked.append((20, "statement_related", release))
                info.append(("statement_related", release))
            else:
                info.append(("statement_matched", release))

        level = max([link.level for link in links] + [text_result.level, statement_level])
        if level == 0 and links and not unofficial:
            verdict = "SAFE"
            official = links[0].official
            reasons = [("official_link", {"domain": links[0].host, "name": official.name})]
            if official.reply_note:
                reasons.append((official.reply_note, {}))
            reasons += info
        elif level == 0 and statement is not None and statement.status == "matched":
            verdict, reasons = "MATCHES_INEC", info
        else:
            verdict = VERDICTS[level]
            ranked.sort(key=lambda r: -r[0])
            reasons = [(key, params) for _, key, params in ranked] if level else info

        return Verdict(verdict, language, reasons, links, text_result, statement)
