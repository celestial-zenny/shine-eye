// node --test extension/test  (also run by tests/test_extension.py)
import assert from "node:assert/strict";
import test from "node:test";

import { decodePunycode } from "../punycode.js";
import { explain, partialRatio, scoreDomain, verdict } from "../scorer.js";

test("official INEC sites and their subdomains are green", () => {
  for (const host of ["inecnigeria.org", "cvr.inecnigeria.org", "inecelectionresults.ng", "INEC.GOV.NG."]) {
    assert.equal(verdict(scoreDomain(host)), "official", host);
  }
});

test("likely fakes are stopped, doubtful ones get a caution, ordinary sites nothing", () => {
  assert.equal(verdict(scoreDomain("inec-pvc-verify.xyz")), "danger");
  assert.equal(verdict(scoreDomain("gvly.xyz")), "danger");
  assert.equal(verdict(scoreDomain("example.com")), "none");
  assert.equal(verdict(scoreDomain("onlinecasino.com")), "none");
});

test("punycode lookalikes are decoded before scoring", () => {
  assert.equal(decodePunycode("necnigeria-w2i"), "іnecnigeria"); // Cyrillic і
  const r = scoreDomain("xn--necnigeria-w2i.org");
  assert.equal(r.domain, "іnecnigeria.org");
  assert.ok(r.reasons.includes("+10 Unicode homoglyphs (IDN)"));
  assert.equal(scoreDomain("xn--!!bad.org").domain, "xn--!!bad.org"); // undecodable: left as is
});

test("partial ratio matches rapidfuzz on known values", () => {
  assert.equal(partialRatio("registration", "registration"), 100);
  assert.ok(partialRatio("recruitment", "recriutment") >= 85);
  assert.ok(partialRatio("election", "xyzabc") < 85);
});

test("every reason has a plain-language explanation", () => {
  const hosts = ["inec-pvc-verify.xyz", "1nec-portal.online", "machinec-voter.com", "imec-registration.com",
    "inec-adhoc.netlify.app", "inecnigeria.org.verify-pvc.top", "inecnigeri.org", "xn--necnigeria-w2i.org", "gvly.xyz"];
  for (const host of hosts) {
    for (const reason of scoreDomain(host).reasons) {
      assert.notEqual(explain(reason), reason.replace(/^\+\d+ /, ""), `no plain wording for: ${reason}`);
    }
  }
});
