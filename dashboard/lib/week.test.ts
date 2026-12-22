import assert from "node:assert/strict";
import { test } from "node:test";

import { lagosDay, summarizeWeek, weekDays } from "./week.ts";

const NOW = new Date("2026-12-21T23:30:00Z"); // 00:30 on 22 Dec in Lagos

test("the week is the 7 Lagos days ending today", () => {
  assert.equal(lagosDay(NOW), "2026-12-22");
  const days = weekDays(NOW);
  assert.deepEqual([days[0], days[6], days.length], ["2026-12-16", "2026-12-22", 7]);
});

test("totals over the week; a missing hunter day is reported, never guessed", () => {
  const hunterDays = ["2026-12-16", "2026-12-17", "2026-12-18", "2026-12-20", "2026-12-21", "2026-12-22"]
    .map((day) => ({ day, checked: 1_000_000 }));
  hunterDays.push({ day: "2026-12-09", checked: 5_000_000 }); // outside the week
  const s = summarizeWeek({
    hunterDays,
    detections: [{ day: "2026-12-17", detections: 8 }, { day: "2026-12-21", detections: 6 }, { day: "2026-12-01", detections: 50 }],
    confirmedAt: ["2026-12-21T23:10:00Z", "2026-12-10T10:00:00Z"],
  }, NOW);
  assert.equal(s.checked, "6,000,000");
  assert.equal(s.checkedDays, "6 of 7 days");
  assert.equal(s.flagged, "14");
  assert.equal(s.confirmed, "fewer than 10"); // one, inside the week (00:10 Lagos on 22 Dec)
  assert.ok(s.hasData);
});

test("no data at all", () => {
  const s = summarizeWeek({ hunterDays: [], detections: [], confirmedAt: [] }, NOW);
  assert.equal(s.checked, "no data");
  assert.equal(s.checkedDays, "0 of 7 days");
  assert.equal(s.flagged, "fewer than 10");
  assert.equal(s.hasData, false);
});

test("bad rows are ignored", () => {
  const s = summarizeWeek({
    hunterDays: [{ day: "2026-12-22", checked: -5 }, { day: "2026-12-22x", checked: 99 }],
    detections: [{ day: "2026-12-22", detections: 1.5 }],
    confirmedAt: ["not a date"],
  }, NOW);
  assert.equal(s.checkedDays, "0 of 7 days");
  assert.equal(s.flagged, "fewer than 10");
});
