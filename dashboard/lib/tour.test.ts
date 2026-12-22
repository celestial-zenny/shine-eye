import assert from "node:assert/strict";
import { test } from "node:test";

import { BOT_EXAMPLE, maskLikeDashboard, TOUR_DOMAIN, tourScore, tourSteps } from "./tour.ts";

test("six steps, each with a title, a caption and a unique id", () => {
  const steps = tourSteps();
  assert.equal(steps.length, 6);
  assert.equal(new Set(steps.map((s) => s.id)).size, 6);
  for (const s of steps) {
    assert.ok(s.title && s.caption && s.body.length > 0, s.id);
    if (s.link) assert.match(s.link.href, /^\/[a-z]+$/);
  }
});

test("the tour address is reserved and is flagged by the real scorer", () => {
  assert.match(TOUR_DOMAIN, /\.example$/);
  const score = tourScore();
  assert.ok(score.score >= 40, `score ${score.score}`);
  assert.match(tourSteps(score)[1].caption, new RegExp(`scores ${score.score} out of 100`));
});

test("the review step shows the address masked, as the dashboard does", () => {
  assert.equal(maskLikeDashboard("inecnigerla-pvc.example"), "ine•••.example");
  assert.ok(!tourSteps()[2].caption.includes(TOUR_DOMAIN));
});

test("only reserved example addresses appear anywhere in the tour", () => {
  const text = JSON.stringify([tourSteps(), BOT_EXAMPLE]);
  for (const m of text.matchAll(/\b[a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:com|org|ng|net|xyz|online|top|info)\b/gi)) {
    assert.fail(`real-looking address in the tour: ${m[0]}`);
  }
});
