import assert from "node:assert/strict";
import { test } from "node:test";

import { check, hostsIn } from "./check.ts";

test("hosts come from links and bare addresses, de-fanged, deduplicated", () => {
  assert.deepEqual(hostsIn("Pay at https://inec-pvc-portal.xyz/pay?x=1 now, or see inecnigeria.org."),
    ["inec-pvc-portal.xyz", "inecnigeria.org"]);
  assert.deepEqual(hostsIn("hxxp://inec-verify[.]top and inec-verify[.]top"), ["inec-verify.top"]);
  assert.deepEqual(hostsIn("no address here, just words."), []);
  assert.deepEqual(hostsIn("someone@mail.example"), []);
  assert.equal(hostsIn("a.example b.example c.example d.example e.example f.example g.example").length, 5);
});

test("official, dangerous and caution verdicts", () => {
  const [official] = check("https://cvr.inecnigeria.org/");
  assert.equal(official.level, "official");
  assert.deepEqual(official.reasons, []);
  const [fake] = check("inecnigeria.org.verify-ng.xyz");
  assert.equal(fake.level, "danger");
  assert.ok(fake.reasons.some((r) => r.includes("inecnigeria.org")));
});

test("no signs is never called safe", () => {
  const [plain] = check("example.com");
  assert.equal(plain.level, "none");
  assert.match(plain.title, /does not mean it is safe/);
  assert.doesNotMatch(plain.title, /^safe/i);
});
