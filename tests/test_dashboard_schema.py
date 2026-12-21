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
create schema auth;
create function auth.jwt() returns jsonb language sql stable as
  $$ select coalesce(nullif(current_setting('request.jwt.claims', true), ''), '{}')::jsonb $$;
grant usage on schema auth to anon, authenticated, service_role;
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
  ('pvc-check.online', 20, 30, '["+40 brand ''inec'' in ''pvccheck''", "+15 suspicious TLD .online"]', 'scan', 'flagged',
   '2026-12-01T09:00:00Z', 's1'),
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


@pytest.mark.parametrize("table", ["domains", "sites"])
def test_raw_tables_are_not_public(psql, table):
    result = psql(f"select count(*) from {table}", role="anon", check=False)
    assert result.returncode != 0 and "permission denied" in result.stderr
    # Signed in but not a reviewer: no rows.
    assert as_user(psql, "stranger@example.org", f"select count(*) from {table}").stdout.strip() == "0"


def as_user(psql, email, sql, check=True):
    """Run ``sql`` as a signed-in Supabase user with this email."""
    return psql(f"set request.jwt.claims = '{{\"email\": \"{email}\"}}';\nset role authenticated;\n{sql}", check=check)


def test_public_domains_masks_unreviewed_addresses(psql):
    rows = psql("select domain, masked, score_band, reasons from public_domains order by domain_score", role="anon").stdout
    assert "pvc-check.online" not in rows
    assert "pvc•••.online|t|medium|[\"+40 brand 'inec'\", \"+15 suspicious TLD .online\"]" in rows
    assert "inec-pvc-verify.xyz|f|high" in rows  # confirmed: shown in full
    assert "inecc-adhoc.top|f|high" in rows      # taken down: shown in full


def test_public_sites_hide_unreviewed_pages(psql):
    row = psql("select host, url, title, screenshot_path, form_actions from public_sites where id = 3", role="anon").stdout
    assert row.strip() == "pvc•••.online||||[]"
    assert psql("select host from public_sites where id = 2", role="anon").stdout.strip() == "inec-pvc-verify.xyz"


@pytest.mark.parametrize("host, masked", [
    ("inecnacional.org", "ine•••.org"),
    ("lotbigpen-inecr4you5.net.ph", "lot•••.net.ph"),
    ("www.inecsa.com.ph", "www•••.com.ph"),
    ("peach.pages.dev", "pea•••.dev"),
    ("ab.ng", "ab•••.ng"),
])
def test_mask_host(psql, host, masked):
    assert psql(f"select mask_host('{host}')", role="anon").stdout.strip() == masked


def test_counts_view(psql):
    assert psql("select flagged, confirmed, campaigns, taken_down from dashboard_counts", role="anon").stdout.strip() \
        == "3|2|1|1"


def test_detections_daily_uses_lagos_time(psql):
    out = psql("select day, detections from detections_daily order by day", role="anon").stdout.split()
    assert out == ["2026-12-01|3"]


def test_anon_can_read_but_not_write(psql):
    assert psql("select count(*) from public_sites", role="anon").stdout.strip() == "3"
    for sql in ("insert into sync_runs values ('x', now(), '{}')", "delete from sites", "update domains set status = 'down'",
                "update public_domains set status = 'down'", "delete from public_sites",
                "insert into public_domains (status) values ('down')"):
        result = psql(sql, role="anon", check=False)
        assert result.returncode != 0 and "permission denied" in result.stderr


def test_service_role_can_write(psql):
    psql("delete from domains where sync_id <> 's2' and domain = 'pvc-check.online'", role="service_role")
    assert psql("select count(*) from public_domains", role="anon").stdout.strip() == "2"


def test_deleting_a_campaign_keeps_its_sites(psql):
    psql("delete from campaigns where id = 'C2'", role="service_role")
    assert psql("select count(*) from public_sites where campaign_id is null", role="anon").stdout.strip() == "3"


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


def test_ledger_checkpoints_are_public_to_read_and_written_only_by_sync(psql):
    row = "insert into ledger_checkpoints values (7, '{h}', '2026-12-21T06:00Z', '0123456789abcdef', 'c2ln', 'cHVi') " \
          "on conflict (seq) do update set signature = excluded.signature"
    psql(row.format(h="a" * 64), role="service_role")
    psql(row.format(h="a" * 64), role="service_role")  # the sync may push the same checkpoint again
    assert psql("select seq, key_id from ledger_checkpoints", role="anon").stdout.strip() == "7|0123456789abcdef"
    for sql in (row.format(h="b" * 64), "delete from ledger_checkpoints", "update ledger_checkpoints set signature = 'x'"):
        result = psql(sql, role="anon", check=False)
        assert result.returncode != 0 and "permission denied" in result.stderr
    bad = psql(row.format(h="not-a-hash").replace("7,", "8,"), role="service_role", check=False)
    assert bad.returncode != 0


REVIEWERS = """insert into reviewers (email, pseudonym, role) values
  ('lead@example.org', 'R1', 'lead'), ('second@example.org', 'R2', 'reviewer')
  on conflict do nothing"""


def test_reviewers_read_full_hostnames_and_queue_actions(psql):
    psql(REVIEWERS)
    hosts = as_user(psql, "Second@Example.org", "select host from sites order by id").stdout.split()
    assert "pvc-check.online" in hosts  # the full name, for reviewers only
    as_user(psql, "second@example.org", "insert into review_actions (site_id, action) values (3, 'confirm')")
    row = psql("select site_id, action, reviewer, applied_at is null from review_actions where site_id = 3").stdout
    assert row.strip() == "3|confirm|R2|t"  # the pseudonym is filled in by the database
    # The same reviewer can't confirm the same site twice.
    again = as_user(psql, "second@example.org", "insert into review_actions (site_id, action) values (3, 'confirm')",
                    check=False)
    assert again.returncode != 0
    # Nor act as somebody else.
    forged = as_user(psql, "second@example.org",
                     "insert into review_actions (site_id, action, reviewer) values (3, 'confirm', 'R1')", check=False)
    assert forged.returncode != 0
    # A different reviewer can.
    as_user(psql, "lead@example.org", "insert into review_actions (site_id, action) values (3, 'confirm')")
    assert psql("select count(*) from review_actions where site_id = 3").stdout.strip() == "2"


def test_non_reviewers_can_not_act(psql):
    psql(REVIEWERS)
    for sql in ("insert into review_actions (site_id, action, reviewer) values (2, 'reject', 'R9')",
                "insert into dismissals values ('x.example', now())",
                "insert into reviewers values ('me@example.org', 'R9', 'lead')"):
        result = as_user(psql, "stranger@example.org", sql, check=False)
        assert result.returncode != 0, sql
    assert as_user(psql, "stranger@example.org", "select count(*) from review_actions").stdout.strip() == "0"
    assert as_user(psql, "stranger@example.org", "select count(*) from reviewers").stdout.strip() == "0"
    as_user(psql, "stranger@example.org", "delete from domains")
    assert psql("select count(*) from domains").stdout.strip() != "0"
    for sql in ("select count(*) from review_actions", "select count(*) from reviewers"):
        result = psql(sql, role="anon", check=False)
        assert result.returncode != 0 and "permission denied" in result.stderr


def test_only_a_lead_adds_reviewers(psql):
    psql(REVIEWERS)
    denied = as_user(psql, "second@example.org", "insert into reviewers values ('new@example.org', 'R7', 'reviewer')",
                     check=False)
    assert denied.returncode != 0
    as_user(psql, "lead@example.org", "insert into reviewers values ('new@example.org', 'R7', 'reviewer')")
    assert as_user(psql, "second@example.org", "select pseudonym from reviewers").stdout.strip() == "R2"  # self only
    psql("delete from reviewers where email = 'new@example.org'")


def test_reviewers_dismiss_and_restore(psql):
    psql(REVIEWERS)
    psql("insert into domains values ('dismiss-me.example', 20, null, '[]', 'certstream', 'flagged', now(), 's1')")
    as_user(psql, "second@example.org", "insert into dismissals values ('dismiss-me.example', now()); "
                                        "delete from domains where domain = 'dismiss-me.example'")
    assert psql("select count(*) from domains where domain = 'dismiss-me.example'").stdout.strip() == "0"
    assert as_user(psql, "second@example.org",
                   "select count(*) from dismissals where domain = 'dismiss-me.example'").stdout.strip() == "1"
    as_user(psql, "second@example.org", "delete from dismissals where domain = 'dismiss-me.example'")
    assert psql("select count(*) from dismissals where domain = 'dismiss-me.example'").stdout.strip() == "0"


def test_check_trends_never_hold_a_count_under_ten(psql):
    psql("insert into check_trends values ('2026-12-14', 'category', 'asks_for_money', 12), "
         "('2026-12-14', 'category', 'fake_portal_link', null)", role="service_role")
    assert psql("select key, count from check_trends order by key", role="anon").stdout.split() == \
        ["asks_for_money|12", "fake_portal_link|"]
    small = psql("insert into check_trends values ('2026-12-14', 'verdict', 'SAFE', 3)", role="service_role", check=False)
    assert small.returncode != 0
    denied = psql("insert into check_trends values ('2026-12-21', 'verdict', 'SAFE', 30)", role="anon", check=False)
    assert denied.returncode != 0 and "permission denied" in denied.stderr


def test_trainer_results_never_hold_fewer_than_ten_answers(psql):
    psql("insert into trainer_results values ('v1', 12, 60), ('v2', null, null)", role="service_role")
    assert psql("select lesson_id, answered, percent_right from trainer_results order by lesson_id",
                role="anon").stdout.split() == ["v1|12|60", "v2||"]
    for bad in ("('v3', 9, 50)", "('v4', 20, 55)", "('v5', 20, null)", "('Robert', 20, 50)"):
        assert psql(f"insert into trainer_results values {bad}", role="service_role", check=False).returncode != 0, bad
    denied = psql("insert into trainer_results values ('v6', 30, 50)", role="anon", check=False)
    assert denied.returncode != 0 and "permission denied" in denied.stderr


def test_official_cert_alerts_are_for_reviewers_only(psql):
    psql(REVIEWERS)
    psql("insert into official_cert_alerts values (1, 'newservice.inecnigeria.org', 'new_name', 'Example CA', null, "
         "'2026-12-21T10:00:00Z')", role="service_role")
    anon = psql("select count(*) from official_cert_alerts", role="anon", check=False)
    assert anon.returncode != 0 and "permission denied" in anon.stderr
    assert as_user(psql, "stranger@example.org", "select count(*) from official_cert_alerts").stdout.strip() == "0"
    assert as_user(psql, "second@example.org", "select name from official_cert_alerts").stdout.strip() == \
        "newservice.inecnigeria.org"
    write = as_user(psql, "lead@example.org", "delete from official_cert_alerts", check=False)
    assert write.returncode != 0 or "DELETE 0" in write.stdout
    bad = psql("insert into official_cert_alerts values (2, 'x.inecnigeria.org', 'other', null, null, now())",
               role="service_role", check=False)
    assert bad.returncode != 0


def _accuracy(psql, confirmed_extra, dismissed):
    """accuracy_counts as anon after adding confirmed domains and dismissals, all rolled back."""
    rows = ",\n".join(f"('acc-c{i}.example', 70, 80, '[]', 'certstream', 'confirmed', now(), 's1')"
                      for i in range(confirmed_extra))
    sql = "begin;\ndelete from dismissals;\n"
    if rows:
        sql += f"insert into domains values {rows};\n"
    if dismissed:
        sql += "insert into dismissals values " + ", ".join(
            f"('acc-d{i}.example', now())" for i in range(dismissed)) + ";\n"
    sql += "set role anon;\nselect confirmed, dismissed, reviewed, precision_k from accuracy_counts;\nreset role;\nrollback;"
    return psql(sql).stdout.strip()


def test_accuracy_counts_hide_small_numbers(psql):
    # The sample has 2 confirmed addresses (one confirmed, one down).
    assert _accuracy(psql, 0, 0) == "|||"
    assert _accuracy(psql, 0, 7) == "|||"           # 9 reviewed: nothing at all
    assert _accuracy(psql, 0, 8) == "||10|2"        # 10 reviewed: total and precision, both parts under 10
    assert _accuracy(psql, 10, 15) == "12|15|27|12"


def test_accuracy_counts_are_read_only_and_name_no_address(psql):
    cols = psql("select string_agg(column_name, ',' order by ordinal_position) from information_schema.columns "
                "where table_name = 'accuracy_counts'").stdout.strip()
    assert cols == "confirmed,dismissed,reviewed,precision_k"
    result = psql("delete from accuracy_counts", role="anon", check=False)
    assert result.returncode != 0
    # Anon still can't read the dismissals the view counts.
    denied = psql("select count(*) from dismissals", role="anon", check=False)
    assert denied.returncode != 0 and "permission denied" in denied.stderr
