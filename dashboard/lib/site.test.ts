import assert from "node:assert/strict";
import test from "node:test";

import { siteUrl } from "./site.ts";

test("siteUrl keeps only an https origin", () => {
  assert.equal(siteUrl("https://shineeye.example.org/some/path?x=1")?.href, "https://shineeye.example.org/");
  assert.equal(siteUrl("http://localhost:3000")?.href, "http://localhost:3000/");
  assert.equal(siteUrl("http://shineeye.example.org"), undefined);
  assert.equal(siteUrl("not a url"), undefined);
  assert.equal(siteUrl(""), undefined);
  assert.equal(siteUrl(undefined), undefined);
});
