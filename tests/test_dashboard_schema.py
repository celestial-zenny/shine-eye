"""The dashboard's Supabase migration, applied to a throwaway local PostgreSQL.

Skipped when PostgreSQL's server binaries are not installed (or when running
as root, which initdb refuses). Supabase's roles and storage schema are
stubbed with the few parts the migration touches.
"""

import glob
import os
import shutil
import subprocess
from pathlib import Path

import pytest

MIGRATIONS = Path(__file__).parent.parent / "dashboard" / "supabase" / "migrations"

STUB = """
create role anon nologin; create role authenticated nologin; create role service_role nologin bypassrls;
grant usage on schema public to anon, authenticated, service_role;
alter default privileges in schema public grant all on tables to anon, authenticated, service_role;
create schema storage;
create table storage.buckets (id text primary key, name text, public boolean,
                              file_size_limit bigint, allowed_mime_types text[]);
"""

SAMPLE = """
insert into campaigns values ('C2', 75, 2, '["same favicon: 2 sites"]', '[]',
                              '2026-12-01T10:00Z', '2026-12-03T10:00Z', 's1');
insert into sites (id, host, url, risk_score, scanned_at, campaign_id, status, html_hash, html_tag_count, sync_id)
values (2, 'inec-pvc-verify.xyz', 'https://inec-pvc-verify.xyz/v', 76, '2026-12-01T10:00Z', 'C2', 'confirmed', 'h', 30, 's1'),
       (3, 'pvc-check.online', 'https://pvc-check.online/', 30, '2026-12-03T10:00Z', 'C2', 'flagged', 'h', 30, 's1'),
       (4, 'inecc-adhoc.top', 'https://inecc-adhoc.top/', 90, '2026-12-01T10:00Z', null, 'down', 'g', 30, 's1');
insert into domains values
  ('inec-pvc-verify.xyz', 70, 76, '[]', 'certstream', 'confirmed', '2026-11-30T23:30:00Z', 's1'),  -- 00:30 in Lagos
  ('pvc-check.online', 20, 30, '[]', 'scan', 'flagged', '2026-12-01T09:00:00Z', 's1'),
  ('inecc-adhoc.top', 85, 90, '[]', 'certstream', 'down', '2026-12-01T10:00:00Z', 's1');
insert into sync_runs values ('s1', '2026-12-04T00:00Z', '{}');
"""


def _pg_bin():
    found = shutil.which("pg_ctl")
    if found:
        return Path(found).parent
    candidates = sorted(glob.glob("/usr/lib/postgresql/*/bin/pg_ctl"))
    return Path(candidates[-1]).parent if candidates else None


@pytest.fixture(scope="module")
def psql(tmp_path_factory):
    bindir = _pg_bin()
    if bindir is None or not shutil.which("psql"):
        pytest.skip("PostgreSQL server binaries not installed")
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        pytest.skip("initdb refuses to run as root")
    data = tmp_path_factory.mktemp("pg")
    sock = tmp_path_factory.mktemp("sock")
    subprocess.run([bindir / "initdb", "-D", data, "-U", "postgres", "--auth=trust"], check=True, capture_output=True)
    # A log file, not a pipe: the server outlives pg_ctl and would hold a pipe open.
    subprocess.run([bindir / "pg_ctl", "-D", data, "-l", data / "server.log", "-o", f"-k {sock} -c listen_addresses=''",
                    "-w", "start"], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)

    def run(sql, role=None, check=True):
        if role:
            sql = f"set role {role};\n{sql}"
        return subprocess.run(["psql", "-h", str(sock), "-U", "postgres", "-d", "postgres", "-v", "ON_ERROR_STOP=1",
                               "-qAtX", "-c", sql], capture_output=True, text=True, check=check)

    try:
        run(STUB)
        for migration in sorted(MIGRATIONS.glob("*.sql")):
            run(migration.read_text())
        run(SAMPLE)
        yield run
    finally:
        subprocess.run([bindir / "pg_ctl", "-D", data, "-m", "immediate", "stop"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)


def test_counts_view(psql):
    assert psql("select flagged, confirmed, campaigns, taken_down from dashboard_counts", role="anon").stdout.strip() \
        == "3|2|1|1"


def test_detections_daily_uses_lagos_time(psql):
    out = psql("select day, detections from detections_daily order by day", role="anon").stdout.split()
    assert out == ["2026-12-01|3"]


def test_anon_can_read_but_not_write(psql):
    assert psql("select count(*) from sites", role="anon").stdout.strip() == "3"
    for sql in ("insert into sync_runs values ('x', now(), '{}')", "delete from sites", "update domains set status = 'down'"):
        result = psql(sql, role="anon", check=False)
        assert result.returncode != 0 and "permission denied" in result.stderr


def test_service_role_can_write(psql):
    psql("delete from domains where sync_id <> 's2' and domain = 'pvc-check.online'", role="service_role")
    assert psql("select count(*) from domains", role="anon").stdout.strip() == "2"


def test_deleting_a_campaign_keeps_its_sites(psql):
    psql("delete from campaigns where id = 'C2'", role="service_role")
    assert psql("select count(*) from sites where campaign_id is null", role="anon").stdout.strip() == "3"


def test_evidence_bucket_is_public(psql):
    assert psql("select public, allowed_mime_types from storage.buckets where id = 'evidence'").stdout.strip() \
        == "t|{image/png,image/webp,application/pdf}"


def test_hunter_daily_is_public_to_read_and_upserted_by_sync(psql):
    upsert = ("insert into hunter_daily values ('2026-12-18', {n}, 31, '2026-12-18T13:35Z') "
              "on conflict (day) do update set checked = excluded.checked")
    psql(upsert.format(n=100), role="service_role")
    psql(upsert.format(n=250), role="service_role")
    assert psql("select day, checked, top_score from hunter_daily", role="anon").stdout.strip() == "2026-12-18|250|31"
    result = psql(upsert.format(n=1), role="anon", check=False)
    assert result.returncode != 0 and "permission denied" in result.stderr
    bad = psql("insert into hunter_daily values ('2026-12-19', 1, 101, now())", role="service_role", check=False)
    assert bad.returncode != 0


def test_dismissals_are_private(psql):
    psql("insert into dismissals values ('lnecnigeria.org', now())", role="service_role")
    assert psql("select count(*) from dismissals", role="service_role").stdout.strip() == "1"
    for sql in ("select count(*) from dismissals", "insert into dismissals values ('x.com', now())"):
        result = psql(sql, role="anon", check=False)
        assert result.returncode != 0 and "permission denied" in result.stderr
