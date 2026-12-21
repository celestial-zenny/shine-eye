"""`shineeye campaigns list`, `show <id>` and `enrich`."""

from __future__ import annotations

import argparse
import json

from rich.console import Console
from rich.table import Table
from rich.text import Text

from shineeye_hunter.livefetch import add_live_flag, warn_unless_live
from shineeye_hunter.campaigns import Campaign, FingerprintStore, cluster
from shineeye_hunter.cli import score_style

DEFAULT_DB = "shineeye_hits.db"


def build_parser(prog: str) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog=f"{prog} campaigns")
    sub = parser.add_subparsers(dest="action", required=True)
    ls = sub.add_parser("list", help="list campaigns (groups of sites sharing a phishing kit)")
    ls.add_argument("--db", default=DEFAULT_DB, help=f"SQLite file (default: {DEFAULT_DB})")
    ls.add_argument("--all", action="store_true", help="also list sites that match no other site")
    ls.add_argument("--json", action="store_true")
    show = sub.add_parser("show", help="show one campaign's sites and the signals linking them")
    show.add_argument("id", help="campaign id, e.g. C3")
    show.add_argument("--db", default=DEFAULT_DB)
    show.add_argument("--json", action="store_true")
    enrich = sub.add_parser(
        "enrich",
        help="look up hosting and registrar for scanned sites (rdap.org, WHOIS and DNS; "
             "never the suspect site) so campaigns can use them",
    )
    enrich.add_argument("ids", nargs="*", type=int, help="site ids (default: suspect sites not looked up yet)")
    enrich.add_argument("--refresh", action="store_true", help="look up again even if already done")
    enrich.add_argument("--db", default=DEFAULT_DB)
    add_live_flag(enrich)
    return parser


def campaign_dict(c: Campaign, with_links: bool = False) -> dict:
    data = {
        "id": c.id,
        "sites": len(c.members),
        "confidence": c.confidence,
        "reasons": c.reasons,
        "first_seen": c.first_seen,
        "last_seen": c.last_seen,
        "members": [
            {"fingerprint_id": m.id, "url": m.final_url, "host": m.host, "title": m.title,
             "risk_score": m.risk_score, "scanned_at": m.scanned_at, "favicon_hash": m.favicon_hash}
            for m in c.members
        ],
    }
    if with_links:
        data["links"] = [
            {"a": l.a, "b": l.b, "confidence": l.confidence, "signals": [s.label for s in l.signals]}
            for l in c.links
        ]
    return data


def render_list(campaigns: list[Campaign], console: Console) -> None:
    if not campaigns:
        console.print("no campaigns yet: scan suspect sites with `shineeye scan <url>` first")
        return
    table = Table(header_style="bold")
    table.add_column("ID", style="cyan")
    table.add_column("Sites", justify="right")
    table.add_column("Confidence", justify="right")
    table.add_column("Hosts", overflow="fold")
    table.add_column("Shared signals", style="dim", overflow="fold")
    table.add_column("Last seen", style="dim")
    for c in campaigns:
        hosts = ", ".join(dict.fromkeys(m.host for m in c.members))
        table.add_row(c.id, str(len(c.members)), Text(str(c.confidence), style=score_style(c.confidence)),
                      hosts, "\n".join(c.reasons[:3]) or "-", c.last_seen[:16].replace("T", " "))
    console.print(table)


def render_show(c: Campaign, console: Console) -> None:
    console.print(f"[bold cyan]{c.id}[/]  {len(c.members)} sites  confidence "
                  f"[{score_style(c.confidence)}] {c.confidence} [/]")
    console.print(f"[dim]first seen {c.first_seen}  last seen {c.last_seen}[/]\n")

    sites = Table(title="Sites", header_style="bold", title_justify="left")
    sites.add_column("#", justify="right")
    sites.add_column("URL", style="cyan", overflow="fold")
    sites.add_column("Title", overflow="fold")
    sites.add_column("Risk", justify="right")
    sites.add_column("Scanned", style="dim")
    for m in c.members:
        risk = Text(str(m.risk_score), style=score_style(m.risk_score)) if m.risk_score is not None else Text("-")
        sites.add_row(str(m.id), m.final_url, m.title or "-", risk, m.scanned_at[:16].replace("T", " "))
    console.print(sites)

    console.print("\n[bold]Why these sites are grouped[/]")
    for reason in c.reasons:
        console.print(f"  • {reason}")

    links = Table(title="\nLinks", header_style="bold", title_justify="left")
    links.add_column("Sites")
    links.add_column("Confidence", justify="right")
    links.add_column("Shared signals", style="dim", overflow="fold")
    for l in sorted(c.links, key=lambda l: -l.confidence):
        links.add_row(f"#{l.a} – #{l.b}", str(l.confidence), "\n".join(s.label for s in l.signals))
    console.print(links)


def enrich(store: FingerprintStore, ids: list[int], refresh: bool, console: Console, lookup=None) -> int:
    """Look up infrastructure for suspect sites. ``lookup(host) -> Infra`` (tests pass a fake)."""
    from shineeye_hunter.campaigns.infra import lookup as default_lookup

    lookup = lookup or default_lookup
    fps = [f for f in store.all() if not f.official]
    if ids:
        known = {f.id for f in fps}
        missing = [i for i in ids if i not in known]
        if missing:
            console.print(f"[bold red]error:[/] no suspect site {', '.join(f'#{i}' for i in missing)}")
            return 1
        fps = [f for f in fps if f.id in ids]
    elif not refresh:
        fps = [f for f in fps if f.infra is None]
    if not fps:
        console.print("nothing to look up: every suspect site has hosting and registrar data")
        return 0
    for f in fps:
        infra = lookup(f.host)
        store.save_infra(f.id, infra)
        where = infra.free_host or ", ".join(infra.ips) or "no IP"
        console.print(f"#{f.id} {f.host}: {infra.registrar or 'registrar unknown'}; {where}")
    return 0


def main(argv: list[str], prog: str = "shineeye", lookup=None) -> int:
    args = build_parser(prog).parse_args(argv)
    console = Console()
    store = FingerprintStore(args.db)
    try:
        if args.action == "enrich":
            warn_unless_live(args.live, "shineeye campaigns enrich", "rdap.org, WHOIS servers and DNS")
            return enrich(store, args.ids, args.refresh, console, lookup)
        fingerprints = store.all()
    finally:
        store.close()

    if args.action == "list":
        campaigns = cluster(fingerprints, include_singletons=args.all)
        if args.json:
            print(json.dumps([campaign_dict(c) for c in campaigns], indent=2))
        else:
            render_list(campaigns, console)
        return 0

    wanted = args.id.upper()
    if not wanted.startswith("C"):
        wanted = "C" + wanted
    match = next((c for c in cluster(fingerprints, include_singletons=True) if c.id == wanted), None)
    if match is None:
        console.print(f"[bold red]error:[/] no campaign {args.id!r}; see `{prog} campaigns list`")
        return 1
    if args.json:
        print(json.dumps(campaign_dict(match, with_links=True), indent=2))
    else:
        render_show(match, console)
    return 0
