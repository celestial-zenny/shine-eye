"""Official INEC links for the bot, read from ``shineeye_hunter/data/official_domains.yaml``.

That file is the only list of official domains. The bot answers SAFE only for its website, portal and
download entries; email and newsletter domains are known to be INEC's (never flagged, never scanned)
but get "No signs found", because nobody should be asked to sign up or pay on them.
"""

from __future__ import annotations

from pathlib import Path

from shineeye_hunter.official import OFFICIAL_DOMAINS_FILE, OfficialDomain, load
from shineeye_hunter.scorer import normalize

DEFAULT_REGISTRY = OFFICIAL_DOMAINS_FILE
OfficialLink = OfficialDomain  # older name, kept for imports


class Registry:
    def __init__(self, path: str | Path = DEFAULT_REGISTRY) -> None:
        self.entries = load(path)
        self.links = [e for e in self.entries if e.safe]

    def lookup(self, host: str) -> OfficialDomain | None:
        """The most specific official entry of any kind covering ``host`` (www. is ignored)."""
        host = normalize(host)
        candidates = [host, host[4:]] if host.startswith("www.") else [host]
        hits = [e for e in self.entries for h in candidates if e.covers(h)]
        return max(hits, key=lambda e: len(e.domain), default=None)

    def match(self, host: str) -> OfficialDomain | None:
        """The entry if the bot may call ``host`` SAFE, else None."""
        entry = self.lookup(host)
        return entry if entry is not None and entry.safe else None
