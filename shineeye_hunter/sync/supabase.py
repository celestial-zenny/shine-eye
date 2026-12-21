"""Write a snapshot to Supabase over its REST (PostgREST) and Storage APIs.

The service key comes from the caller (``sync_cli`` reads it from the
environment) and is only ever sent in request headers; error messages
never include it.

Order matters, so a failure part-way leaves the dashboard consistent:
files are uploaded first, then rows are upserted (campaigns before the
sites that point at them), and only when everything succeeded are rows
from older runs deleted.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

import httpx

from shineeye_hunter.sync.collect import Snapshot

BUCKET = "evidence"
CHUNK = 500
CONFLICT_KEYS = {"campaigns": "id", "sites": "id", "domains": "domain", "official_links": "domain",
                 "hunter_daily": "day", "dismissals": "domain", "check_trends": "week,kind,key",
                 "trainer_results": "lesson_id", "official_cert_alerts": "id",
                 "ledger_checkpoints": "seq"}
PRUNE_ORDER = ("domains", "sites", "campaigns", "official_links")  # sites go before the campaigns they point at
FILE_PREFIXES = ("screenshots", "packs")


class SupabaseError(RuntimeError):
    pass


class SupabaseClient:
    def __init__(self, url: str, key: str, *, transport: httpx.BaseTransport | None = None,
                 timeout: float = 60.0) -> None:
        if not url.startswith("https://") and not url.startswith("http://localhost") \
                and not url.startswith("http://127.0.0.1"):
            raise ValueError("SUPABASE_URL must be an https:// URL")
        # New sb_publishable_/sb_secret_ keys are not JWTs: Supabase wants them in the
        # apikey header only. Legacy JWT keys also go in Authorization.
        headers = {"apikey": key}
        if not key.startswith("sb_"):
            headers["Authorization"] = f"Bearer {key}"
        self.http = httpx.Client(
            base_url=url.rstrip("/"),
            headers=headers,
            transport=transport,
            timeout=timeout,
        )

    def close(self) -> None:
        self.http.close()

    def _check(self, response: httpx.Response, what: str) -> httpx.Response:
        if response.status_code >= 400:
            detail = response.text[:300].replace("\n", " ")
            raise SupabaseError(f"{what} failed: HTTP {response.status_code} {detail}")
        return response

    def upsert(self, table: str, rows: list[dict]) -> None:
        for start in range(0, len(rows), CHUNK):
            self._check(self.http.post(
                f"/rest/v1/{table}",
                params={"on_conflict": CONFLICT_KEYS[table]},
                headers={"Prefer": "resolution=merge-duplicates,return=minimal"},
                json=rows[start:start + CHUNK],
            ), f"upsert into {table}")

    def insert(self, table: str, row: dict) -> None:
        self._check(self.http.post(f"/rest/v1/{table}", headers={"Prefer": "return=minimal"}, json=row),
                    f"insert into {table}")

    def delete_stale(self, table: str, sync_id: str) -> None:
        self._check(self.http.delete(f"/rest/v1/{table}", params={"sync_id": f"neq.{sync_id}"},
                                     headers={"Prefer": "return=minimal"}), f"prune {table}")

    def select(self, table: str, columns: str = "*", **filters: str) -> list[dict]:
        """Rows of ``table``; ``filters`` are PostgREST filters such as ``order="first_seen.desc"``."""
        return self._check(self.http.get(f"/rest/v1/{table}", params={"select": columns, **filters}),
                           f"read {table}").json()

    def update(self, table: str, values: dict, **filters: str) -> None:
        """PATCH the rows matching PostgREST ``filters`` (such as ``id="eq.4"``)."""
        self._check(self.http.patch(f"/rest/v1/{table}", params=filters, headers={"Prefer": "return=minimal"},
                                    json=values), f"update {table}")

    def delete_rows(self, table: str, column: str, values: list[str]) -> None:
        for value in values:
            self._check(self.http.delete(f"/rest/v1/{table}", params={column: f"eq.{value}"},
                                         headers={"Prefer": "return=minimal"}), f"delete from {table}")

    def list_files(self, prefix: str) -> set[str]:
        names: set[str] = set()
        offset = 0
        while True:
            page = self._check(self.http.post(
                f"/storage/v1/object/list/{BUCKET}",
                json={"prefix": prefix, "limit": 1000, "offset": offset},
            ), f"list {prefix}/ in storage").json()
            names.update(f"{prefix}/{item['name']}" for item in page if item.get("name"))
            if len(page) < 1000:
                return names
            offset += len(page)

    def upload(self, path: str, data: bytes, content_type: str) -> None:
        # Paths contain the file's SHA-256, so the content behind a URL never changes.
        self._check(self.http.post(
            f"/storage/v1/object/{BUCKET}/{path}",
            content=data,
            headers={"Content-Type": content_type, "x-upsert": "true",
                     "cache-control": "max-age=31536000"},
        ), f"upload {path}")


def run_sync(snapshot: Snapshot, client: SupabaseClient, *, sync_id: str | None = None,
             now: datetime | None = None, on_progress=None) -> dict:
    """Mirror ``snapshot`` into Supabase. Returns what was written."""
    sync_id = sync_id or uuid.uuid4().hex
    now = now or datetime.now(timezone.utc)
    say = on_progress or (lambda message: None)

    existing: set[str] = set()
    if snapshot.uploads:
        for prefix in FILE_PREFIXES:
            existing |= client.list_files(prefix)
    uploaded = 0
    for item in {u.path: u for u in snapshot.uploads}.values():
        if item.path in existing:
            continue
        say(f"uploading {item.path} ({len(item.data) // 1024} KB)")
        client.upload(item.path, item.data, item.content_type)
        uploaded += 1

    for table, rows in snapshot.tables().items():
        if rows:
            say(f"writing {len(rows)} {table}")
            client.upsert(table, [{**row, "sync_id": sync_id} for row in rows])
    for table in PRUNE_ORDER:
        client.delete_stale(table, sync_id)

    counts = {**snapshot.counts(), "files_uploaded": uploaded}
    client.insert("sync_runs", {"id": sync_id, "synced_at": now.isoformat(timespec="seconds"), "counts": counts})
    return {"sync_id": sync_id, **counts}


def push_day_stats(snapshot: Snapshot, client: SupabaseClient) -> int:
    """Upsert the hunter's daily totals. Returns how many days were sent.

    Kept apart from ``run_sync`` so the totals still go out while nothing has
    been flagged, and so a project without the hunter_daily table yet only
    loses the stats strip, not the whole sync.
    """
    if snapshot.hunter_days:
        client.upsert("hunter_daily", snapshot.hunter_days)
    return len(snapshot.hunter_days)


def push_trends(client: SupabaseClient, rows: list[dict]) -> int:
    """Upsert the bot's weekly counts. Counts under 10 are checked again here and sent as null."""
    from shineeye_hunter.bot.trends import publishable

    rows = publishable(rows)
    if rows:
        client.upsert("check_trends", rows)
    return len(rows)


def push_trainer(client: SupabaseClient, rows: list[dict]) -> int:
    """Upsert per-lesson quiz results. Under 10 answers is checked again here and sent as null."""
    from shineeye_hunter.bot.quiz import checked

    rows = checked(rows)
    if rows:
        client.upsert("trainer_results", rows)
    return len(rows)


def push_official_cert_alerts(client: SupabaseClient, rows: list[dict]) -> int:
    """Upsert the official-domain certificate alerts (reviewers only can read them)."""
    if rows:
        client.upsert("official_cert_alerts", rows)
    return len(rows)


# ---- Dismissals made from another machine ----------------------------------------------------
# `shineeye hits dismiss --remote` records the address in the private `dismissals` table and
# removes it from `domains` at once; the hunter's own sync reads the table so it doesn't put the
# address back. Only the address and the time are stored there: names and notes stay local.

def fetch_dismissals(client: SupabaseClient) -> set[str]:
    return {row["domain"] for row in client.select("dismissals", "domain")}


def dismiss_remote(client: SupabaseClient, domains: list[str], *, now: datetime | None = None) -> None:
    at = (now or datetime.now(timezone.utc)).isoformat(timespec="seconds")
    client.upsert("dismissals", [{"domain": d, "dismissed_at": at} for d in domains])
    # Only addresses flagged from the certificate feed: a scanned site has its own review.
    for d in domains:
        client._check(client.http.delete("/rest/v1/domains", params={"domain": f"eq.{d}", "source": "eq.certstream"},
                                         headers={"Prefer": "return=minimal"}), "delete from domains")


def restore_remote(client: SupabaseClient, domains: list[str]) -> list[str]:
    """Remove dismissals; returns the ones that existed. The address comes back at the next sync."""
    existing = fetch_dismissals(client)
    found = [d for d in domains if d in existing]
    client.delete_rows("dismissals", "domain", found)
    return found


def push_checkpoints(client: SupabaseClient, checkpoints: list, public_keys: dict[str, str]) -> int:
    """Upsert the signed ledger checkpoints (public). Entries themselves stay private: their subjects may
    name addresses nobody has reviewed. Idempotent: keyed by seq."""
    # Rows signed by a key this machine no longer holds keep the public key already stored for them.
    known = [{**cp.to_dict(), "public_key": public_keys[cp.key_id]} for cp in checkpoints if cp.key_id in public_keys]
    other = [cp.to_dict() for cp in checkpoints if cp.key_id not in public_keys]
    for rows in (known, other):
        if rows:
            client.upsert("ledger_checkpoints", rows)
    return len(known) + len(other)


# The /review page queues confirm/reject actions in `review_actions` (the dashboard holds no service
# key). The hunter's sync applies them to its own database, which writes the ledger entries, and marks
# each one done with its result.
def fetch_review_actions(client: SupabaseClient) -> list[dict]:
    return client.select("review_actions", "id,site_id,action,reviewer", applied_at="is.null", order="id.asc")


def mark_review_action(client: SupabaseClient, action_id: int, result: str, *, now: datetime | None = None) -> None:
    at = (now or datetime.now(timezone.utc)).isoformat(timespec="seconds")
    client.update("review_actions", {"applied_at": at, "result": result[:200]}, id=f"eq.{int(action_id)}")
