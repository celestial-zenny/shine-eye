import assert from "node:assert/strict";
import { test } from "node:test";

import { countText, shapeTrends, type TrendRow } from "./trends.ts";

test("counts under 10 never show as a number", () => {
  assert.equal(countText(null), "fewer than 10");
  assert.equal(countText(9), "fewer than 10");
  assert.equal(countText(0), "fewer than 10");
  assert.equal(countText(10), "10");
  assert.equal(countText(1234), "1,234");
});

test("weeks come newest first, every category listed, small counts hidden again", () => {
  const rows: TrendRow[] = [
    { week: "2026-12-07", kind: "category", key: "asks_for_money", count: 12 },
    { week: "2026-12-14", kind: "category", key: "asks_for_money", count: 30 },
    { week: "2026-12-14", kind: "category", key: "fake_portal_link", count: 4 }, // should never arrive; hidden anyway
    { week: "2026-12-14", kind: "verdict", key: "DANGEROUS", count: null },
    { week: "2026-12-14", kind: "verdict", key: "UNSUPPORTED", count: 50 },
    { week: "2026-12-14", kind: "category", key: "not_a_category", count: 99 },
    { week: "bad", kind: "category", key: "asks_for_money", count: 99 },
  ];
  const weeks = shapeTrends(rows);
  assert.deepEqual(weeks.map((w) => w.week), ["2026-12-14", "2026-12-07"]);
  const latest = weeks[0];
  assert.equal(latest.categories.length, 6);
  assert.equal(latest.categories[0].text, "30");
  assert.equal(latest.categories.find((c) => c.key === "fake_portal_link")!.text, "fewer than 10");
  assert.equal(latest.categories.find((c) => c.key === "fake_portal_link")!.count, null);
  assert.deepEqual(latest.verdicts.map((v) => [v.key, v.text]), [["DANGEROUS", "fewer than 10"]]);
});
