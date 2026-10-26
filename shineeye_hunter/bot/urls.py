"""Find links in a chat message, including bare and defanged domains."""

from __future__ import annotations

import re
from urllib.parse import urlsplit

from shineeye_hunter.scorer import FREE_HOSTS, SUSPICIOUS_TLDS

MAX_URLS = 3  # each link may cost a page scan

# TLDs accepted for bare domains ("inec-pvc.xyz/apply"). Links with a scheme
# are accepted whatever their TLD.
BARE_TLDS = frozenset(
    {
        "com", "org", "net", "ng", "gov", "edu", "info", "biz", "co", "io", "me", "app", "dev",
        "ly", "gl", "to", "cc", "us", "uk", "gh", "za", "ke", "news", "link", "website", "space",
        "tk", "ml", "ga", "cf", "gq", "pw", "ru", "cn", "in", "tech", "pro", "page", "ws",
    }
    | SUSPICIOUS_TLDS
    | {host.rsplit(".", 1)[-1] for host in FREE_HOSTS}
)

_DEFANG = [(re.compile(r"\[\.\]|\(\.\)|\{\.\}|\[dot\]|\(dot\)", re.I), "."), (re.compile(r"hxxp", re.I), "http")]
_SCHEME_URL = re.compile(r"\bhttps?://[^\s<>\"']+", re.I)
_BARE = re.compile(r"(?<![@\w.\-/])((?:[\w\-]+\.)+([a-z]{2,24}))(?![\w\-])(/[^\s<>\"']*)?", re.I)
_TRAILING = ".,;:!?)]}'\"*_~"


def undefang(text: str) -> str:
    for pattern, repl in _DEFANG:
        text = pattern.sub(repl, text)
    return text


def extract_urls(text: str, limit: int = MAX_URLS) -> list[str]:
    """Distinct http(s) URLs in order of appearance, at most ``limit``."""
    text = undefang(text)
    found: list[tuple[int, str]] = []
    spans: list[tuple[int, int]] = []
    for m in _SCHEME_URL.finditer(text):
        found.append((m.start(), m.group(0).rstrip(_TRAILING)))
        spans.append(m.span())
    for m in _BARE.finditer(text):
        if any(a <= m.start() < b for a, b in spans):
            continue
        if m.group(2).lower() not in BARE_TLDS:
            continue
        found.append((m.start(), "http://" + m.group(0).rstrip(_TRAILING)))

    urls: list[str] = []
    for _, url in sorted(found):
        if urlsplit(url).hostname and url not in urls:
            urls.append(url)
    return urls[:limit]


def host_of(url: str) -> str:
    try:
        return (urlsplit(url).hostname or "").lower()
    except ValueError:
        return ""


def defang(domain: str) -> str:
    """inec-pvc.xyz -> inec-pvc[.]xyz, so WhatsApp does not make it a link."""
    return domain.replace(".", "[.]")
