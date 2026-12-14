"""Backfill from crt.sh: offline, with a fake HTTP getter."""

import json
from datetime import datetime, timezone

from shineeye_hunter import backfill, backfill_cli
from shineeye_hunter.db import HitStore

NOW = datetime(2026, 12, 14, tzinfo=timezone.utc)


def body(*rows):
    return json.dumps([
        {"common_name": cn, "name_value": nv, "entry_timestamp": ts, "not_before": ts}
        for cn, nv, ts in rows
    ])


PAGES = {
    "inec": body(
        ("inecnigeria.org", "inecnigeria.org\nwww.inecnigeria.org", "2026-11-01T10:00:00.123"),
        ("pvc-inecnigeria.online", "*.pvc-inecnigeria.online\npvc-inecnigeria.online", "2026-12-01T08:00:00"),
        ("pvc-inecnigeria.online", "pvc-inecnigeria.online", "2026-12-03T08:00:00"),
        ("marinecorps.com", "marinecorps.com", "2026-12-02T00:00:00"),
        ("old-inec-pvc.xyz", "old-inec-pvc.xyz", "2024-01-01T00:00:00"),
    ),
    "pvc": "[]",
    "timeout": "",
    "errorpage": "<html>502</html>",
}


def fake_get(fail=()):
    calls = []

    def get(url):
        calls.append(url)
        term = url.split("q=%25")[1].split("%25")[0]
        if term in fail:
            raise OSError("502 Bad Gateway")
        return PAGES.get(term, "[]")

    get.calls = calls
    return get


def test_parse_splits_names_and_strips_wildcards():
    names = {c.domain for c in backfill.parse_entries(PAGES["inec"])}
    assert "pvc-inecnigeria.online" in names and "www.inecnigeria.org" in names
    assert not any(n.startswith("*") for n in names)


def test_collect_keeps_earliest_date_and_drops_old():
    got = backfill.collect(["inec", "pvc"], days=365, get=fake_get(), pause=0, now=NOW)
    assert got["pvc-inecnigeria.online"] == datetime(2026, 12, 1, 8, tzinfo=timezone.utc)
    assert "old-inec-pvc.xyz" not in got


def test_only_crtsh_is_contacted():
    get = fake_get()
    backfill.collect(["inec", "1nec"], get=get, pause=0, now=NOW)
    assert get.calls and all(u.startswith("https://crt.sh/?") for u in get.calls)


def test_failed_term_is_reported_and_others_still_run():
    errors = []
    got = backfill.collect(["pvc", "inec"], get=fake_get(fail={"pvc"}), pause=0, retries=1,
                           now=NOW, on_error=lambda t, e: errors.append(t))
    assert errors == ["pvc"] and "pvc-inecnigeria.online" in got


def test_save_uses_log_date_and_skips_official(tmp_path):
    store = HitStore(tmp_path / "h.db")
    names = backfill.collect(["inec"], get=fake_get(), pause=0, now=NOW)
    hits = backfill.score_and_save(names, store)
    rows = {d: (s, f) for d, s, _, f in store.all()}
    assert "pvc-inecnigeria.online" in rows
    assert rows["pvc-inecnigeria.online"][1].startswith("2026-12-01")
    assert not {"inecnigeria.org", "www.inecnigeria.org", "marinecorps.com"} & rows.keys()
    assert all(new for *_, new in hits)
    assert not any(new for *_, new in backfill.score_and_save(names, store))


def test_cli_dry_run_saves_nothing(tmp_path, capsys):
    db = tmp_path / "h.db"
    assert backfill_cli.main(["--dry-run", "--db", str(db), "--days", "100000", "--term", "inec"], get=fake_get()) == 0
    out = capsys.readouterr().out
    assert "pvc-inecnigeria.online" in out and "dry run" in out
    assert not db.exists()


def test_cli_saves_and_fails_only_if_every_query_fails(tmp_path):
    db = tmp_path / "h.db"
    assert backfill_cli.main(["--db", str(db), "--days", "100000", "--term", "inec"], get=fake_get()) == 0
    assert HitStore(db).all()
    assert backfill_cli.main(["--db", str(db), "--term", "inec"], get=fake_get(fail={"inec"})) == 1


def test_empty_or_html_answer_is_a_failure_not_zero_results():
    errors = []
    counts = {}
    backfill.collect(["timeout", "errorpage", "pvc"], get=fake_get(), pause=0, retries=1, now=NOW,
                     on_error=lambda t, e: errors.append(t), on_result=lambda t, n: counts.update({t: n}))
    assert errors == ["timeout", "errorpage"]
    assert counts == {"pvc": 0}


def test_default_terms_are_narrow():
    assert "inec" not in backfill.DEFAULT_TERMS and len(backfill.DEFAULT_TERMS) >= 20
    assert all(len(t) >= 5 for t in backfill.DEFAULT_TERMS)
