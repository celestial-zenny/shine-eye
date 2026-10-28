import assert from "node:assert/strict";
import { test } from "node:test";

import { fillDays, formatDate, formatDateTime, hostAndPath, plural, storageUrl, whatsappLink } from "./format.ts";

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
