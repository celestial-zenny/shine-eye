import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import { FROZEN, pct, shapeFrozen, shapeLive, wilson } from "./accuracy.ts";

test("Wilson interval matches eval/run_eval.py", () => {
  // 231 of 231: the domains set's precision interval in eval/results.json.
  const [lo, hi] = wilson(231, 231)!;
  assert.ok(Math.abs(lo - 0.983641739793972) < 1e-9);
  assert.equal(hi, 1);
  const [a, b] = wilson(7, 10)!;
  assert.ok(a > 0.39 && a < 0.4 && b > 0.89 && b < 0.9);
  assert.equal(wilson(0, 0), null);
  assert.equal(wilson(11, 10), null);
  assert.equal(wilson(1.5, 10), null);
});

test("percentages keep a decimal only near the ends", () => {
  assert.equal(pct(1), "100%");
  assert.equal(pct(0.9429), "94%");
  assert.equal(pct(0.9955), "99.5%");
  assert.equal(pct(0.99996), "99.9%");
  assert.equal(pct(0.00004), "0.1%");
  assert.equal(pct(0), "0%");
  assert.equal(pct(null), "not measured");
});

test("live precision appears only from 10 reviewed flags, and small counts never show", () => {
  const none = shapeLive(null);
  assert.deepEqual(none, { confirmed: "fewer than 10", dismissed: "fewer than 10", reviewed: "fewer than 10", precision: null });
  const ten = shapeLive({ confirmed: null, dismissed: null, reviewed: 10, precision_k: 2 });
  assert.equal(ten.confirmed, "fewer than 10");
  assert.equal(ten.reviewed, "10");
  assert.equal(ten.precision!.text, "20%");
  assert.match(ten.precision!.range, /^\d+% to \d+%$/);
  // A row that should never arrive (reviewed under 10) is still treated as not ready.
  assert.equal(shapeLive({ confirmed: 4, dismissed: 3, reviewed: 7, precision_k: 4 }).precision, null);
  assert.equal(shapeLive({ confirmed: 4, dismissed: 3, reviewed: 7, precision_k: 4 }).confirmed, "fewer than 10");
  assert.equal(shapeLive({ confirmed: 12, dismissed: 15, reviewed: 27, precision_k: 12 }).precision!.text, "44%");
});

test("frozen results carry every set, and no address or message", () => {
  const lines = shapeFrozen();
  assert.deepEqual(lines.map((l) => l.key), ["domains", "live_fp", "messages", "negation", "condemnation", "quoted"]);
  for (const s of FROZEN.sets) {
    assert.equal(s.tp + s.fp + s.fn + s.tn, s.n, s.key);
  }
  const raw = readFileSync(new URL("./accuracy.json", import.meta.url), "utf8");
  // No hostname-shaped string anywhere (eval/... file paths are the only dotted strings allowed).
  const strings = [...raw.matchAll(/"([^"]*)"/g)].map((m) => m[1]);
  for (const s of strings) {
    if (s.startsWith("eval/")) continue;
    assert.doesNotMatch(s, /[a-z0-9-]\.[a-z]{2,}/i, s);
  }
});
