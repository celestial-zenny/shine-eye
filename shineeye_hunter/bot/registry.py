"""Registry of official INEC links (``data/official_links.yaml``)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

from shineeye_hunter.scorer import normalize

DEFAULT_REGISTRY = Path(__file__).parent / "data" / "official_links.yaml"


@dataclass(frozen=True)
class OfficialLink:
    name: str
    domain: str
    url: str
    include_subdomains: bool = False

    def covers(self, host: str) -> bool:
        return host == self.domain or (self.include_subdomains and host.endswith("." + self.domain))


class Registry:
    def __init__(self, path: str | Path = DEFAULT_REGISTRY) -> None:
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
        self.links = [
            OfficialLink(
                name=str(entry["name"]),
                domain=normalize(str(entry["domain"])),
                url=str(entry.get("url") or f"https://{entry['domain']}"),
                include_subdomains=bool(entry.get("include_subdomains", False)),
            )
            for entry in data.get("links") or []
        ]

    def match(self, host: str) -> OfficialLink | None:
        """The most specific official entry covering ``host`` (www. is ignored)."""
        host = normalize(host)
        candidates = [host, host[4:]] if host.startswith("www.") else [host]
        hits = [link for link in self.links for h in candidates if link.covers(h)]
        return max(hits, key=lambda link: len(link.domain), default=None)
