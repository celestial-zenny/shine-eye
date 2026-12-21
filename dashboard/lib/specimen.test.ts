import assert from "node:assert/strict";
import { test } from "node:test";

import { EXAMPLE_DOMAIN, isConfirmed, pickSpecimen } from "./specimen.ts";

const row = (domain: string, status: string, first_seen: string, masked = status === "flagged") =>
  ({ domain, status, first_seen, masked });

test("never shows an unconfirmed address", () => {
  const rows = [row("ine•••.org", "flagged", "2026-12-20T10:00Z"), row("lot•••.net.ph", "flagged", "2026-12-21T10:00Z")];
  const pick = pickSpecimen(rows);
  assert.equal(pick.example, true);
  assert.equal(pick.row.domain, EXAMPLE_DOMAIN);
});

test("a flagged row is never confirmed, even if unmasked by mistake", () => {
  assert.equal(isConfirmed(row("inec-real-looking.xyz", "flagged", "2026-12-21T10:00Z", false)), false);
  assert.equal(isConfirmed(row("inec-pvc.xyz", "confirmed", "2026-12-21T10:00Z", true)), false);
});

test("uses the newest confirmed fake", () => {
  const rows = [
    row("ine•••.org", "flagged", "2026-12-21T12:00Z"),
    row("inec-old.xyz", "down", "2026-12-01T10:00Z"),
    row("inec-new.top", "confirmed", "2026-12-10T10:00Z"),
  ];
  const pick = pickSpecimen(rows);
  assert.equal(pick.example, false);
  assert.equal(pick.row.domain, "inec-new.top");
});

test("the example address is reserved and can't be a real site", () => {
  assert.match(EXAMPLE_DOMAIN, /\.example$/);
});
