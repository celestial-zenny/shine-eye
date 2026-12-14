"""Kit fingerprints and campaign clustering, without a browser."""

import base64
import json
from types import SimpleNamespace

import pytest

from shineeye_hunter.campaigns import Fingerprint, FingerprintStore, cluster, compare
from shineeye_hunter.campaigns.fingerprint import fingerprint_capture, html_structure, short_hash
from shineeye_hunter.cli import main

KIT_TAGS = ("html head meta title link script body div strong div h2 p form input input "
            "input input button p div span span").split()
OTHER_TAGS = ("html head meta title script style body header h1 nav a a main section h3 p "
              "table tr th th tr td td section label input label input button footer small").split()


def fp(id, **kw) -> Fingerprint:
    """A fingerprint sharing nothing with others unless fields are passed in."""
    seed = id if id is not None else kw.get("host", "x")
    base = dict(
        id=id, url=f"https://site{seed}.xyz/", final_url=f"https://site{seed}.xyz/", host=f"site{seed}.xyz",
        title=f"Site {seed}", html_tags=[f"t{seed}_{i}" for i in range(25)], html_hash=f"h{seed}",
        script_hashes=[], style_hashes=[], favicon_hash=None, form_fields=[], form_actions=[],
        scanned_at=f"2026-11-0{(id or 0) % 9 + 1}T10:00:00+00:00",
    )
    base.update(kw)
    return Fingerprint(**base)


# --- fingerprinting -------------------------------------------------------

def test_html_structure_ignores_text_and_attributes():
    a = '<html><body><div class="x" id="1"><p>PVC verification</p><img src="a.png"/></div></body></html>'
    b = '<HTML><body><div><p>Ad-hoc staff recruitment, apply now</p><img src="b.png"></div></body></html>'
    assert html_structure(a) == html_structure(b) == ["html", "body", "div", "p", "img"]


def capture_stub(**kw):
    base = dict(url="https://x.xyz/", final_url="https://x.xyz/", title="  INEC   Portal ", html="<html></html>",
                resources=[], inline_scripts=[], inline_styles=[], field_names=[], forms=[], favicon=None)
    base.update(kw)
    return SimpleNamespace(**base)


def resource(kind, url, sha):
    return SimpleNamespace(kind=kind, url=url, sha256=sha * 4)


def test_fingerprint_skips_cdn_files_and_tiny_inline_code():
    long_js = "var operator = 'kit-a'; function send(d) { return fetch('/c', {method: 'POST', body: d}); }"
    result = fingerprint_capture(capture_stub(
        resources=[resource("script", "https://cdnjs.cloudflare.com/jquery.js", "aaaa"),
                   resource("script", "https://x.xyz/kit.js", "bbbb"),
                   resource("stylesheet", "https://fonts.googleapis.com/css", "cccc")],
        inline_scripts=["go()", long_js, "  " + long_js.replace(" ", "\n  ") + "\n"],
    ))
    # The CDN file and the 4-character snippet are skipped; the two inline
    # copies differ only in whitespace, so they hash the same.
    assert result.script_hashes == sorted(["b" * 16, short_hash(long_js)])
    assert result.style_hashes == []
    assert result.title == "INEC Portal"


def test_fingerprint_fields_actions_and_official_flag():
    result = fingerprint_capture(capture_stub(
        url="https://cvr.inecnigeria.org/", final_url="https://cvr.inecnigeria.org/",
        field_names=["NIN", "bvn", "nin", " "], forms=["", "https://evil.xyz/api/collect?x=1", "javascript:void(0)"],
    ))
    assert result.form_fields == ["bvn", "nin"]
    assert result.form_actions == ["/api/collect", "javascript:"]
    assert result.official is True


def test_favicon_hash_is_shodan_style():
    mmh3 = pytest.importorskip("mmh3")
    data = b"\x00\x00\x01\x00fake icon bytes" * 20
    result = fingerprint_capture(capture_stub(favicon=data))
    assert result.favicon_hash == mmh3.hash(base64.encodebytes(data))
    assert isinstance(result.favicon_hash, int)


# --- pairwise signals -----------------------------------------------------

@pytest.mark.parametrize(
    "shared,linked",
    [
        (dict(favicon_hash=123), True),
        (dict(script_hashes=["js1"]), True),
        (dict(html_tags=KIT_TAGS, html_hash="same"), True),
        (dict(style_hashes=["css1"]), False),
        (dict(form_fields=["bvn", "nin"]), False),
        (dict(form_actions=["/collect"]), False),
        (dict(title="Same Title"), False),
    ],
)
def test_only_strong_signals_link_sites(shared, linked):
    signals = compare(fp(1, **shared), fp(2, **shared))
    assert signals, "the shared value should be reported"
    assert any(s.strong for s in signals) is linked


def test_similar_html_structure_links():
    variant = KIT_TAGS[:12] + ["ul", "li", "li"] + KIT_TAGS[12:]
    signals = compare(fp(1, html_tags=KIT_TAGS, html_hash="a"), fp(2, html_tags=variant, html_hash="b"))
    assert [s.label for s in signals] == ["HTML structure 94% similar"]


def test_different_html_structure_does_not_link():
    assert compare(fp(1, html_tags=KIT_TAGS, html_hash="a"), fp(2, html_tags=OTHER_TAGS, html_hash="b")) == []


def test_tiny_pages_are_not_compared_on_structure():
    tags = ["html", "head", "body", "p"]
    assert compare(fp(1, html_tags=tags, html_hash="x"), fp(2, html_tags=tags, html_hash="x")) == []


def test_confidence_adds_points_and_caps_at_100():
    shared = dict(favicon_hash=1, script_hashes=["j"], html_tags=KIT_TAGS, html_hash="h", style_hashes=["c"])
    campaigns = cluster([fp(1, **shared), fp(2, **shared)])
    assert campaigns[0].confidence == 100
    campaigns = cluster([fp(1, favicon_hash=1, title="T"), fp(2, favicon_hash=1, title="T")])
    assert campaigns[0].confidence == 50


# --- values copied from official INEC pages -------------------------------

def official(**kw):
    return fp(9, url="https://inecnigeria.org/", final_url="https://inecnigeria.org/",
              host="inecnigeria.org", official=True, **kw)


def test_favicon_copied_from_official_site_is_ignored():
    fps = [official(favicon_hash=777), fp(1, favicon_hash=777), fp(2, favicon_hash=777)]
    assert cluster(fps) == []


def test_html_copied_from_official_site_is_ignored():
    fps = [official(html_tags=KIT_TAGS, html_hash="o"),
           fp(1, html_tags=KIT_TAGS, html_hash="o"), fp(2, html_tags=KIT_TAGS + ["p"], html_hash="p")]
    assert cluster(fps) == []


def test_official_sites_are_never_campaign_members():
    fps = [official(script_hashes=["js"]), fp(1, script_hashes=["js2"]), fp(2, script_hashes=["js2"])]
    (campaign,) = cluster(fps)
    assert [m.id for m in campaign.members] == [1, 2]


# --- clustering -----------------------------------------------------------

def test_clusters_are_transitive_and_explain_themselves():
    fps = [
        fp(1, favicon_hash=5),
        fp(2, favicon_hash=5, script_hashes=["j"]),
        fp(3, script_hashes=["j"]),  # links to 1 only through 2
        fp(4, favicon_hash=6),       # unrelated
    ]
    (campaign,) = cluster(fps)
    assert campaign.id == "C1"
    assert [m.id for m in campaign.members] == [1, 2, 3]
    assert campaign.confidence == 40  # weakest member's best link
    assert any("same favicon (mmh3 5)" in r and "2 sites" in r for r in campaign.reasons)
    singles = cluster(fps, include_singletons=True)
    assert [c.id for c in singles] == ["C1", "C4"]


# --- storage and CLI ------------------------------------------------------

def test_store_round_trip_and_rescan_keeps_id(tmp_path):
    store = FingerprintStore(tmp_path / "db.sqlite")
    first = fp(None, favicon_hash=-42, script_hashes=["a", "b"], form_fields=["nin"], html_tags=KIT_TAGS)
    first_id = store.save(first)
    again = fp(None, favicon_hash=-42, title="Changed", html_tags=KIT_TAGS)
    assert store.save(again) == first_id
    (loaded,) = store.all()
    assert loaded.title == "Changed" and loaded.favicon_hash == -42 and loaded.html_tags == KIT_TAGS
    store.close()


@pytest.fixture
def campaign_db(tmp_path):
    db = tmp_path / "hits.db"
    store = FingerprintStore(db)
    for f in [fp(None, final_url="https://a.xyz/", host="a.xyz", favicon_hash=5, title="Site 1", risk_score=90),
              fp(None, final_url="https://b.top/", host="b.top", favicon_hash=5, title="Site 1"),
              fp(None, final_url="https://c.site/", host="c.site", favicon_hash=8, title="Other")]:
        store.save(f)
    store.close()
    return str(db)


def test_campaigns_list_cli(campaign_db, capsys):
    assert main(["campaigns", "list", "--db", campaign_db, "--json"]) == 0
    (campaign,) = json.loads(capsys.readouterr().out)
    assert campaign["id"] == "C1" and campaign["sites"] == 2
    assert [m["host"] for m in campaign["members"]] == ["a.xyz", "b.top"]

    assert main(["campaigns", "list", "--db", campaign_db, "--all", "--json"]) == 0
    assert len(json.loads(capsys.readouterr().out)) == 2


def test_campaigns_show_cli(campaign_db, capsys):
    assert main(["campaigns", "show", "c1", "--db", campaign_db, "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["links"] == [{"a": 1, "b": 2, "confidence": 50,
                              "signals": ["same favicon (mmh3 5)", "same title ('Site 1')"]}]
    assert main(["campaigns", "show", "C1", "--db", campaign_db]) == 0
    assert "Why these sites are grouped" in capsys.readouterr().out
    assert main(["campaigns", "show", "C99", "--db", campaign_db]) == 1


# --- hosting and registrar (infrastructure) signals -------------------------

from shineeye_hunter.campaigns.infra import Infra, from_lookups  # noqa: E402


def infra(**kw) -> Infra:
    base = dict(registrar=None, created=None, nameservers=[], ips=[], networks=[], free_host=None)
    base.update(kw)
    return Infra(**base)


def labels(signals):
    return [s.label for s in signals]


def test_infra_alone_never_links_two_sites():
    shared = infra(registrar="Cheap Names Ltd", created="2026-11-01", nameservers=["ns1.x.net", "ns2.x.net"],
                   ips=["203.0.113.7"], networks=["203.0.113.0/24"])
    a, b = fp(1, infra=shared), fp(2, infra=shared)
    signals = compare(a, b)
    assert {s.points for s in signals} == {20, 15}
    assert not any(s.strong for s in signals)
    assert cluster([a, b]) == []


def test_infra_adds_confidence_and_reasons_to_a_kit_link():
    kit = dict(favicon_hash=1234)
    plain = cluster([fp(1, **kit), fp(2, **kit)])[0]
    a = fp(1, **kit, infra=infra(ips=["203.0.113.7"], registrar="Cheap Names Ltd", created="2026-11-01"))
    b = fp(2, **kit, infra=infra(ips=["203.0.113.7"], registrar="cheap names ltd ", created="2026-11-05"))
    enriched = cluster([a, b])[0]
    assert enriched.confidence == plain.confidence + 20 + 15
    assert any("same hosting IP (203.0.113.7)" in r for r in enriched.reasons)
    assert any("registered 4 day(s) apart" in r for r in enriched.reasons)


def test_registrar_needs_close_dates_and_network_only_without_shared_ip():
    a = infra(registrar="R", created="2026-11-01", ips=["203.0.113.7"], networks=["203.0.113.0/24"])
    b = infra(registrar="R", created="2026-11-20", ips=["203.0.113.9"], networks=["203.0.113.0/24"])
    assert labels(compare(fp(1, infra=a), fp(2, infra=b))) == ["same hosting network (203.0.113.0/24)"]


def test_free_hosts_and_official_infrastructure_are_ignored():
    free = infra(ips=["198.51.100.1"], networks=["198.51.100.0/24"], free_host="netlify.app")
    assert compare(fp(1, infra=free), fp(2, infra=free)) == []
    ns = ["ns1.gov.ng", "ns2.gov.ng"]
    official = fp(9, official=True, host="inecnigeria.org", infra=infra(nameservers=ns, ips=["192.0.2.5"]))
    a, b = fp(1, favicon_hash=1, infra=infra(nameservers=ns, ips=["192.0.2.5"])), fp(2, favicon_hash=1, infra=infra(nameservers=ns, ips=["192.0.2.5"]))
    reasons = cluster([official, a, b])[0].reasons
    assert not any("name servers" in r or "hosting IP" in r for r in reasons)


def test_infra_from_lookups_keeps_no_registrant_data():
    from shineeye_hunter.takedown.lookup import Hosting, Network, Registration

    reg = Registration("x.xyz", source="rdap", registrar="R", created="2026-11-01", nameservers=["NS1.X.NET."],
                       abuse_email="abuse@r.example")
    host = Hosting("x.xyz", None, ips=["203.0.113.7"],
                   networks=[Network("203.0.113.7", range="203.0.113.0/24"), Network("203.0.113.8", error="timeout")])
    got = from_lookups(reg, host)
    assert (got.registrar, got.nameservers, got.networks) == ("R", ["ns1.x.net"], ["203.0.113.0/24"])
    assert "abuse" not in got.to_json()
    assert from_lookups(Registration("x.xyz", error="down"), None).registrar is None


def test_enrich_saves_lookups_and_campaigns_use_them(tmp_path, capsys):
    from shineeye_hunter import campaigns_cli

    db = tmp_path / "hits.db"
    store = FingerprintStore(db)
    for f in (fp(None, host="a.xyz", favicon_hash=7), fp(None, host="b.xyz", favicon_hash=7)):
        store.save(f)
    store.close()
    seen = []

    def fake_lookup(host):
        seen.append(host)
        return infra(ips=["203.0.113.7"], registrar="R", created="2026-11-01")

    assert campaigns_cli.main(["enrich", "--db", str(db)], lookup=fake_lookup) == 0
    assert seen == ["a.xyz", "b.xyz"]
    assert campaigns_cli.main(["enrich", "--db", str(db)], lookup=fake_lookup) == 0  # nothing left to do
    assert seen == ["a.xyz", "b.xyz"]
    assert campaigns_cli.main(["enrich", "99", "--db", str(db)], lookup=fake_lookup) == 1
    capsys.readouterr()
    assert campaigns_cli.main(["list", "--json", "--db", str(db)]) == 0
    reasons = json.loads(capsys.readouterr().out)[0]["reasons"]
    assert any("same hosting IP" in r for r in reasons) and any("same registrar" in r for r in reasons)
