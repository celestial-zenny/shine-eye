import assert from "node:assert/strict";
import { test } from "node:test";

import { cleanCode, cleanDomain, cleanEmail, cleanSiteId, dismiss, loadReview, progressFor, queueAction, sendCode } from "./review.ts";

const cfg = { url: "https://project.supabase.test", key: "anon-key" };

function fakeFetch(routes: Record<string, unknown>, calls: { url: string; init?: RequestInit }[] = []) {
  return (async (url: string | URL, init?: RequestInit) => {
    calls.push({ url: String(url), init });
    const path = String(url).replace(cfg.url, "").split("?")[0];
    if (!(path in routes)) return new Response("{}", { status: 404 });
    const body = routes[path];
    if (body instanceof Response) return body;
    return new Response(body === undefined ? "" : JSON.stringify(body), { status: 200 });
  }) as typeof fetch;
}

test("signed out: nothing is fetched and no data comes back", async () => {
  const calls: { url: string }[] = [];
  const state = await loadReview(cfg, undefined, fakeFetch({}, calls));
  assert.deepEqual(state, { kind: "signed-out" });
  assert.equal(calls.length, 0);
});

test("a signed-in account that is not a reviewer gets no data", async () => {
  const calls: { url: string }[] = [];
  const state = await loadReview(cfg, "token", fakeFetch({ "/rest/v1/rpc/reviewer_pseudonym": null }, calls));
  assert.deepEqual(state, { kind: "not-a-reviewer" });
  assert.equal(calls.length, 1);
});

test("an expired token signs the reviewer out", async () => {
  const state = await loadReview(cfg, "old", fakeFetch({ "/rest/v1/rpc/reviewer_pseudonym": new Response("", { status: 401 }) }));
  assert.deepEqual(state, { kind: "signed-out" });
});

test("a reviewer's requests carry their own token, never a service key", async () => {
  const calls: { url: string; init?: RequestInit }[] = [];
  const state = await loadReview(cfg, "user-token", fakeFetch({
    "/rest/v1/rpc/reviewer_pseudonym": "R2", "/rest/v1/sites": [], "/rest/v1/domains": [],
    "/rest/v1/review_actions": [], "/rest/v1/dismissals": [],
    "/rest/v1/official_cert_alerts": [{ id: 1, name: "new.inecnigeria.org", kind: "new_name", issuer: "Example CA",
      previous_issuer: null, seen_at: "2026-12-21T10:00:00Z" }],
  }, calls));
  assert.equal(state.kind, "reviewer");
  assert.equal(state.kind === "reviewer" && state.certAlerts.length, 1);
  assert.ok(calls.some((c) => c.url.includes("/rest/v1/official_cert_alerts")));
  for (const call of calls) {
    const headers = call.init?.headers as Record<string, string>;
    assert.equal(headers.Authorization, "Bearer user-token");
    assert.equal(headers.apikey, "anon-key");
    assert.equal(call.init?.cache, "no-store");
  }
});

test("progress counts applied and queued confirmations, and knows if one is mine", () => {
  const site = { id: 4, host: "h.example", url: "", title: "", risk_score: 80, scanned_at: "", status: "flagged", confirmations: 1 };
  const queued = [{ id: 1, site_id: 4, action: "confirm" as const, reviewer: "R2", created_at: "" },
                  { id: 2, site_id: 5, action: "confirm" as const, reviewer: "R1", created_at: "" }];
  assert.deepEqual(progressFor(site, queued, "R2"), { count: 2, label: "2 of 2", mine: true });
  assert.deepEqual(progressFor({ ...site, confirmations: 0 }, [], "R1"), { count: 0, label: "0 of 2", mine: false });
});

test("inputs are checked before anything is sent", () => {
  assert.equal(cleanDomain(" Inec-PVC.example. "), "inec-pvc.example");
  assert.equal(cleanDomain("x.example/?a=1"), null);
  assert.equal(cleanDomain("eq.x&select=*"), null);
  assert.equal(cleanSiteId("12"), 12);
  assert.equal(cleanSiteId("1;drop"), null);
  assert.equal(cleanEmail(" Reviewer@Example.org "), "reviewer@example.org");
  assert.equal(cleanEmail("not an email"), null);
  assert.equal(cleanCode("123 456"), "123456");
  assert.equal(cleanCode("abc"), null);
});

test("sign-in codes go only to existing accounts", async () => {
  const calls: { url: string; init?: RequestInit }[] = [];
  assert.equal(await sendCode(cfg, "r@example.org", fakeFetch({ "/auth/v1/otp": {} }, calls)), "sent");
  assert.deepEqual(JSON.parse(String(calls[0].init?.body)), { email: "r@example.org", create_user: false });
});

test("the email limit is reported; other refusals look like a sent code", async () => {
  const limited = fakeFetch({ "/auth/v1/otp": new Response("{}", { status: 429 }) });
  assert.equal(await sendCode(cfg, "r@example.org", limited), "busy");
  const noAccount = fakeFetch({ "/auth/v1/otp": new Response("{}", { status: 422 }) });
  assert.equal(await sendCode(cfg, "nobody@example.org", noAccount), "failed");
});

test("actions: the database fills in the reviewer; dismiss records, then removes", async () => {
  const calls: { url: string; init?: RequestInit }[] = [];
  const f = fakeFetch({ "/rest/v1/review_actions": undefined, "/rest/v1/dismissals": undefined, "/rest/v1/domains": undefined }, calls);
  await queueAction(cfg, "t", 4, "confirm", f);
  assert.deepEqual(JSON.parse(String(calls[0].init?.body)), { site_id: 4, action: "confirm" });
  await dismiss(cfg, "t", "inec-pvc.example", f);
  assert.match(calls[1].url, /dismissals\?on_conflict=domain$/);
  assert.equal(calls[2].init?.method, "DELETE");
  assert.match(calls[2].url, /domains\?domain=eq\.inec-pvc\.example&source=eq\.certstream$/);
});

test("a project without the alerts table still loads the review page", async () => {
  const state = await loadReview(cfg, "user-token", fakeFetch({
    "/rest/v1/rpc/reviewer_pseudonym": "R1", "/rest/v1/sites": [], "/rest/v1/domains": [],
    "/rest/v1/review_actions": [], "/rest/v1/dismissals": [],
    "/rest/v1/official_cert_alerts": new Response("missing", { status: 404 }),
  }));
  assert.equal(state.kind, "reviewer");
  assert.deepEqual(state.kind === "reviewer" && state.certAlerts, []);
});
