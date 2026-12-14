"""Group fingerprints into campaigns (sites likely built from one kit).

Every pair of non-official sites is compared on these signals:

    signal                                   points  strong
    same favicon hash                          40     yes
    shares a script (external or inline)       40     yes
    identical HTML structure                   40     yes
    HTML structure >= 90% similar              30     yes
    shares a stylesheet                        20
    same form field names (2+ fields)          20
    same form action path                      15
    same page title                            10
    same hosting IP address                    20
    same name servers                          15
    same registrar, registered <= 7 days apart 15
    same hosting network (different IP)        10

The last four come from registry and DNS lookups (`shineeye campaigns
enrich`, or a takedown pack) and are never strong on their own: big hosts,
cheap registrars and DNS providers are shared by many unrelated sites. They
add confidence and reasons to a link that a kit signal already made. IPs and
networks on free hosts (netlify.app and the like) are ignored.

Two sites are linked when they share at least one *strong* signal. The link
confidence is the sum of the points, capped at 100. Campaigns are the
connected groups of linked sites. A campaign's confidence is its weakest
member's best link, so one loosely attached site pulls the number down.

Any value that also appears on an official INEC page is ignored. Clones
copy the real site's favicon, scripts and markup, so sharing those shows
that both sites copied INEC, not that one operator runs them.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from rapidfuzz.distance import Indel

from shineeye_hunter.campaigns.infra import parse_date

from shineeye_hunter.campaigns.fingerprint import Fingerprint

HTML_SIMILARITY_THRESHOLD = 0.90
REGISTERED_DAYS_APART = 7
MIN_TAGS_FOR_STRUCTURE = 20  # tiny pages (parking, error pages) all look alike


@dataclass(frozen=True)
class Signal:
    key: str  # identifies the shared value, for aggregating across a campaign
    label: str
    points: int
    strong: bool


@dataclass
class Link:
    a: int
    b: int
    signals: list[Signal]

    @property
    def confidence(self) -> int:
        return min(100, sum(s.points for s in self.signals))


@dataclass
class Campaign:
    id: str
    members: list[Fingerprint]
    links: list[Link]
    confidence: int
    reasons: list[str] = field(default_factory=list)

    @property
    def first_seen(self) -> str:
        return min(m.scanned_at for m in self.members)

    @property
    def last_seen(self) -> str:
        return max(m.scanned_at for m in self.members)


@dataclass
class _Official:
    favicons: set
    scripts: set
    styles: set
    html_hashes: set
    structures: list[list[str]]
    ips: set = field(default_factory=set)
    networks: set = field(default_factory=set)
    nameservers: set = field(default_factory=set)


def _official_values(fps: list[Fingerprint]) -> _Official:
    official = [f for f in fps if f.official]
    return _Official(
        favicons={f.favicon_hash for f in official if f.favicon_hash is not None},
        scripts={h for f in official for h in f.script_hashes},
        styles={h for f in official for h in f.style_hashes},
        html_hashes={f.html_hash for f in official},
        structures=[f.html_tags for f in official if len(f.html_tags) >= MIN_TAGS_FOR_STRUCTURE],
        ips={ip for f in official if f.infra for ip in f.infra.ips},
        networks={n for f in official if f.infra for n in f.infra.networks},
        nameservers={frozenset(f.infra.nameservers) for f in official if f.infra and f.infra.nameservers},
    )


def _copies_official_structure(fp: Fingerprint, official: _Official) -> bool:
    return any(
        Indel.normalized_similarity(fp.html_tags, tags) >= HTML_SIMILARITY_THRESHOLD
        for tags in official.structures
    )


def compare(a: Fingerprint, b: Fingerprint, official: _Official | None = None) -> list[Signal]:
    """Signals two sites share."""
    official = official or _Official(set(), set(), set(), set(), [])
    signals: list[Signal] = []

    if a.favicon_hash is not None and a.favicon_hash == b.favicon_hash and a.favicon_hash not in official.favicons:
        signals.append(Signal(f"favicon:{a.favicon_hash}", f"same favicon (mmh3 {a.favicon_hash})", 40, True))

    shared_js = (set(a.script_hashes) & set(b.script_hashes)) - official.scripts
    if shared_js:
        names = ", ".join(sorted(shared_js))
        signals.append(Signal(f"js:{names}", f"shares {len(shared_js)} script(s) ({names})", 40, True))

    if len(a.html_tags) >= MIN_TAGS_FOR_STRUCTURE and len(b.html_tags) >= MIN_TAGS_FOR_STRUCTURE:
        both_copy_official = a.html_hash in official.html_hashes or (
            official.structures
            and _copies_official_structure(a, official)
            and _copies_official_structure(b, official)
        )
        if not both_copy_official:
            if a.html_hash == b.html_hash:
                signals.append(Signal(f"html:{a.html_hash}", f"identical HTML structure ({a.html_hash})", 40, True))
            else:
                sim = Indel.normalized_similarity(a.html_tags, b.html_tags)
                if sim >= HTML_SIMILARITY_THRESHOLD:
                    signals.append(Signal("html:similar", f"HTML structure {sim:.0%} similar", 30, True))

    shared_css = (set(a.style_hashes) & set(b.style_hashes)) - official.styles
    if shared_css:
        names = ", ".join(sorted(shared_css))
        signals.append(Signal(f"css:{names}", f"shares {len(shared_css)} stylesheet(s) ({names})", 20, False))

    if len(a.form_fields) >= 2 and a.form_fields == b.form_fields:
        names = ", ".join(a.form_fields)
        signals.append(Signal(f"fields:{names}", f"same form fields ({names})", 20, False))

    shared_actions = set(a.form_actions) & set(b.form_actions)
    if shared_actions:
        paths = ", ".join(sorted(shared_actions))
        signals.append(Signal(f"action:{paths}", f"same form action ({paths})", 15, False))

    if a.title and a.title.lower() == b.title.lower():
        signals.append(Signal(f"title:{a.title.lower()}", f"same title ({a.title!r})", 10, False))

    if a.infra and b.infra:
        signals.extend(_infra_signals(a.infra, b.infra, official))
    return signals


def _infra_signals(a, b, official: _Official) -> list[Signal]:
    signals: list[Signal] = []
    if not (a.free_host or b.free_host):
        shared_ips = (set(a.ips) & set(b.ips)) - official.ips
        if shared_ips:
            ips = ", ".join(sorted(shared_ips))
            signals.append(Signal(f"ip:{ips}", f"same hosting IP ({ips})", 20, False))
        else:
            shared_nets = (set(a.networks) & set(b.networks)) - official.networks
            if shared_nets:
                nets = ", ".join(sorted(shared_nets))
                signals.append(Signal(f"net:{nets}", f"same hosting network ({nets})", 10, False))

    if a.nameservers and set(a.nameservers) == set(b.nameservers) \
            and frozenset(a.nameservers) not in official.nameservers:
        ns = ", ".join(sorted(a.nameservers))
        signals.append(Signal(f"ns:{ns}", f"same name servers ({ns})", 15, False))

    if a.registrar and b.registrar and a.registrar.strip().lower() == b.registrar.strip().lower():
        da, db = parse_date(a.created), parse_date(b.created)
        if da and db and abs((da - db).days) <= REGISTERED_DAYS_APART:
            days = abs((da - db).days)
            signals.append(Signal(f"registrar:{a.registrar.strip().lower()}",
                                  f"same registrar ({a.registrar}), registered {days} day(s) apart", 15, False))
    return signals


def find_links(fps: list[Fingerprint]) -> list[Link]:
    official = _official_values(fps)
    suspects = [f for f in fps if not f.official]
    links = []
    for i, a in enumerate(suspects):
        for b in suspects[i + 1:]:
            signals = compare(a, b, official)
            if any(s.strong for s in signals):
                links.append(Link(a.id, b.id, signals))
    return links


def cluster(fps: list[Fingerprint], include_singletons: bool = False) -> list[Campaign]:
    """Campaigns, largest first. Ids are ``C<lowest member id>``."""
    by_id = {f.id: f for f in fps if not f.official}
    links = find_links(fps)

    parent = {i: i for i in by_id}

    def root(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for link in links:
        ra, rb = root(link.a), root(link.b)
        if ra != rb:
            parent[max(ra, rb)] = min(ra, rb)

    groups: dict[int, list[int]] = {}
    for i in by_id:
        groups.setdefault(root(i), []).append(i)

    campaigns = []
    for members in groups.values():
        if len(members) < 2 and not include_singletons:
            continue
        member_set = set(members)
        inner = [l for l in links if l.a in member_set]
        campaigns.append(_build(sorted(members), inner, by_id))
    campaigns.sort(key=lambda c: (-len(c.members), -c.confidence, c.id))
    return campaigns


def _build(member_ids: list[int], links: list[Link], by_id: dict[int, Fingerprint]) -> Campaign:
    best: dict[int, int] = {i: 0 for i in member_ids}
    shared: dict[str, tuple[Signal, set[int]]] = {}
    for link in links:
        for end in (link.a, link.b):
            best[end] = max(best[end], link.confidence)
        for sig in link.signals:
            entry = shared.setdefault(sig.key, (sig, set()))
            entry[1].update((link.a, link.b))

    reasons = []
    for sig, sites in sorted(shared.values(), key=lambda e: (-len(e[1]), -e[0].points, e[0].label)):
        label = "HTML structure >= 90% similar" if sig.key == "html:similar" else sig.label
        reasons.append(f"{label}: {len(sites)} sites")

    confidence = min(best.values()) if len(member_ids) > 1 else 0
    return Campaign(
        id=f"C{member_ids[0]}",
        members=[by_id[i] for i in member_ids],
        links=links,
        confidence=confidence,
        reasons=reasons,
    )


def campaign_of(fps: list[Fingerprint], fingerprint_id: int) -> Campaign | None:
    for campaign in cluster(fps):
        if any(m.id == fingerprint_id for m in campaign.members):
            return campaign
    return None
