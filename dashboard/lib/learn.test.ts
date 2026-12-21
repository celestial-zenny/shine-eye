import assert from "node:assert/strict";
import { test } from "node:test";

import { AUDIENCES, LESSONS, loadBest, pickRound, saveBest } from "./learn.ts";

test("lessons are bundled: 6 per audience", () => {
  assert.equal(AUDIENCES.length, 4);
  for (const a of AUDIENCES) assert.equal(LESSONS.filter((l) => l.audience === a.key).length, 6);
});

test("a round has 5 of the audience's lessons with both answers", () => {
  let seed = 1;
  const random = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);
  for (const a of AUDIENCES) {
    for (let i = 0; i < 20; i++) {
      const round = pickRound(LESSONS, a.key, random);
      assert.equal(round.length, 5);
      assert.ok(round.every((l) => l.audience === a.key));
      assert.equal(new Set(round.map((l) => l.id)).size, 5);
      assert.equal(new Set(round.map((l) => l.answer)).size, 2);
    }
  }
});

test("best scores survive odd or blocked storage", () => {
  const mem = new Map<string, string>();
  const store = { getItem: (k: string) => mem.get(k) ?? null, setItem: (k: string, v: string) => void mem.set(k, v) };
  assert.deepEqual(saveBest("voter", 3, store), { voter: 3 });
  assert.deepEqual(saveBest("voter", 2, store), { voter: 3 });
  assert.deepEqual(saveBest("voter", 5, store), { voter: 5 });
  mem.set("shineeye-learn-best", "{not json");
  assert.deepEqual(loadBest(store), {});
  mem.set("shineeye-learn-best", JSON.stringify({ voter: 99, polling_staff: 2, evil: 1 }));
  assert.deepEqual(loadBest(store), { polling_staff: 2 });
  const throwing = { getItem: () => { throw new Error("blocked"); }, setItem: () => { throw new Error("blocked"); } };
  assert.deepEqual(loadBest(throwing), {});
  assert.deepEqual(saveBest("voter", 1, throwing), { voter: 1 });
  assert.deepEqual(loadBest(null), {});
});
