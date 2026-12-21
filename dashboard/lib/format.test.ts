import assert from "node:assert/strict";
import { test } from "node:test";

import {
  compareToOfficial, fillDays, formatDate, formatDateTime, formatTime, hostAndPath, plural, storageUrl, summarizeHunter, telegramLink, whatsappLink,
} from "./format.ts";

test("whatsappLink accepts international numbers only", () => {
  assert.equal(whatsappLink("+234 801 234 5678"), "https://wa.me/2348012345678");
  assert.equal(whatsappLink("2348012345678"), "https://wa.me/2348012345678");
  assert.equal(whatsappLink(""), null);
  assert.equal(whatsappLink(undefined), null);
  assert.equal(whatsappLink("08012345678"), null); // local format: wa.me needs the country code
  assert.equal(whatsappLink("234801234567890123"), null);
  assert.equal(whatsappLink("javascript:alert(1)"), null);
});

test("hostAndPath drops the scheme", () => {
  assert.deepEqual(hostAndPath("https://Inec-PVC.xyz/v/[number]"), { host: "inec-pvc.xyz", path: "/v/[number]" });
  assert.deepEqual(hostAndPath("https://inec-pvc.xyz/"), { host: "inec-pvc.xyz", path: "" });
  assert.deepEqual(hostAndPath("not a url"), { host: "not a url", path: "" });
});

test("dates are shown in Nigerian time", () => {
  assert.equal(formatDate("2026-11-30T23:30:00Z"), "1 Dec 2026");
  assert.equal(formatDateTime("2026-11-30T23:30:00Z"), "1 Dec 2026, 00:30 WAT");
  assert.equal(formatDate(null), "–");
});

test("fillDays covers the last 30 Lagos days with zeros", () => {
  const days = fillDays([{ day: "2026-12-01", detections: 3 }, { day: "2026-10-01", detections: 9 }],
    new Date("2026-12-01T23:30:00Z")); // already 2 Dec in Lagos
  assert.equal(days.length, 30);
  assert.equal(days.at(-1)?.day, "2026-12-02");
  assert.equal(days[0].day, "2026-11-03");
  assert.equal(days.at(-2)?.detections, 3);
  assert.equal(days.reduce((sum, d) => sum + d.detections, 0), 3);
});

test("storageUrl encodes the object path", () => {
  assert.equal(storageUrl("https://x.supabase.co/", "packs/ab cd.pdf"),
    "https://x.supabase.co/storage/v1/object/public/evidence/packs/ab%20cd.pdf");
});

test("plural", () => {
  assert.equal(plural(1, "site"), "1 site");
  assert.equal(plural(1200, "site"), "1,200 sites");
});

const OFFICIAL = ["inecnigeria.org", "cvr.inecnigeria.org", "inecelectionresults.ng", "inec.gov.ng"];

test("compareToOfficial marks a swapped letter", () => {
  const c = compareToOfficial("1necnigeria.org", OFFICIAL);
  assert.equal(c.kind, "lookalike");
  if (c.kind !== "lookalike") return;
  assert.equal(c.genuine, "inecnigeria.org");
  assert.deepEqual(c.segments, [{ text: "1", mark: "changed" }, { text: "necnigeria.org", mark: "same" }]);
  assert.deepEqual(c.swaps, [{ fake: "1", real: "i" }]);
});

test("compareToOfficial marks added and missing letters", () => {
  const added = compareToOfficial("inecnigeriaa.org", OFFICIAL);
  assert.equal(added.kind, "lookalike");
  if (added.kind === "lookalike") assert.deepEqual(added.swaps, [{ fake: "a", real: "" }]);
  const missing = compareToOfficial("inecngeria.org", OFFICIAL);
  assert.equal(missing.kind, "lookalike");
  if (missing.kind === "lookalike") {
    assert.deepEqual(missing.swaps, [{ fake: "", real: "i" }]);
    assert.equal(missing.segments.map((s) => s.text).join(""), "inecngeria.org");
  }
});

test("compareToOfficial lines the fake up with the real address letter by letter", () => {
  const c = compareToOfficial("inecngeriaa.org", OFFICIAL);
  assert.equal(c.kind, "lookalike");
  if (c.kind !== "lookalike") return;
  assert.equal(c.pairs.map((p) => p.real).join(""), "inecnigeria.org");
  assert.equal(c.pairs.map((p) => p.fake).join(""), "inecngeriaa.org");
  assert.deepEqual(c.pairs.filter((p) => p.mark !== "same"), [
    { fake: "", real: "i", mark: "missing" },
    { fake: "a", real: "", mark: "added" },
  ]);
});

test("compareToOfficial finds a borrowed INEC name", () => {
  const c = compareToOfficial("cvr-inecnigeria.online", OFFICIAL);
  assert.equal(c.kind, "borrowed");
  if (c.kind !== "borrowed") return;
  assert.equal(c.name, "inecnigeria");
  assert.equal(c.genuine, "inecnigeria.org");
  assert.deepEqual(c.segments.map((s) => s.mark), ["same", "borrowed", "same"]);
  const plain = compareToOfficial("inec-pvc-portal.xyz", OFFICIAL);
  assert.equal(plain.kind === "borrowed" && plain.name, "inec");
});

test("compareToOfficial leaves unrelated and genuine domains unmarked", () => {
  assert.equal(compareToOfficial("gvly.xyz", OFFICIAL).kind, "none");
  assert.equal(compareToOfficial("example.com", []).kind, "none");
  assert.equal(compareToOfficial("inecnigeria.org", OFFICIAL).kind, "borrowed"); // never shown: official domains score 0
});

test("summarizeHunter totals the last 7 Lagos days and spots a silent hunter", () => {
  const now = new Date("2026-12-18T13:40:00Z"); // 14:40 in Lagos
  const rows = [
    { day: "2026-12-11", checked: 1000, top_score: 50, last_seen: "2026-12-11T22:00:00Z" }, // 8 days ago: left out
    { day: "2026-12-18", checked: 300, top_score: 31, last_seen: "2026-12-18T13:35:00Z" },
    { day: "2026-12-12", checked: 20, top_score: 9, last_seen: "2026-12-12T23:00:00Z" },
  ];
  const s = summarizeHunter(rows, now)!;
  assert.equal(s.latest.day, "2026-12-18");
  assert.equal(s.isToday, true);
  assert.equal(s.weekChecked, 320);
  assert.equal(s.lastSeen, "2026-12-18T13:35:00Z");
  assert.equal(s.stale, false);

  const later = summarizeHunter(rows, new Date("2026-12-19T09:00:00Z"))!;
  assert.equal(later.isToday, false);
  assert.equal(later.stale, true);

  assert.equal(summarizeHunter([], now), null);
});

test("formatTime shows Lagos time", () => {
  assert.equal(formatTime("2026-12-18T13:35:00Z"), "14:35 WAT");
});

test("telegramLink accepts bot usernames only", () => {
  assert.equal(telegramLink("@ShineEyeCheckBot"), "https://t.me/ShineEyeCheckBot");
  assert.equal(telegramLink("shineeye_bot"), "https://t.me/shineeye_bot");
  assert.equal(telegramLink(""), null);
  assert.equal(telegramLink(undefined), null);
  assert.equal(telegramLink("someperson"), null); // not a bot name
  assert.equal(telegramLink("https://evil.test/bot"), null);
  assert.equal(telegramLink("1abcbot"), null);
});
