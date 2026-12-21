// "Spot the fake" in the browser. Everything happens here: no request is ever made, and the only
// thing kept is the best score per audience in this browser's localStorage (if it is allowed at all).

import data from "./lessons.json" with { type: "json" };

export type Lang = "en" | "pcm";
export type Text = { en: string; pcm: string };
export type Lesson = { id: string; audience: string; answer: "real" | "fake"; scenario: Text; clues: Text[]; habit: Text };
export type Audience = { key: string; label: string };

export const LESSONS = data.lessons as Lesson[];
export const AUDIENCES = data.audiences as Audience[];
export const ROUND = 5;
const STORE_KEY = "shineeye-learn-best";

/** A round of ``size`` lessons for one audience, in random order, with at least one real and one fake. */
export function pickRound(lessons: Lesson[], audience: string, random: () => number = Math.random, size = ROUND): Lesson[] {
  const pool = lessons.filter((l) => l.audience === audience);
  let chosen: Lesson[] = [];
  for (let attempt = 0; attempt < 20; attempt++) {
    const shuffled = [...pool];
    for (let i = shuffled.length - 1; i > 0; i--) {
      const j = Math.floor(random() * (i + 1));
      [shuffled[i], shuffled[j]] = [shuffled[j], shuffled[i]];
    }
    chosen = shuffled.slice(0, Math.min(size, shuffled.length));
    if (new Set(chosen.map((l) => l.answer)).size === 2) break;
  }
  return chosen;
}

export function text(t: Text, lang: Lang): string {
  return t[lang] || t.en;
}

type Storage = { getItem(k: string): string | null; setItem(k: string, v: string): void };

function storage(): Storage | null {
  try {
    return typeof window === "undefined" ? null : window.localStorage;
  } catch {
    return null; // blocked (private mode, settings): the trainer still works, it just doesn't remember
  }
}

export function loadBest(store: Storage | null = storage()): Record<string, number> {
  try {
    const parsed = JSON.parse(store?.getItem(STORE_KEY) ?? "{}");
    const out: Record<string, number> = {};
    for (const a of AUDIENCES) {
      const v = parsed?.[a.key];
      if (Number.isInteger(v) && v >= 0 && v <= ROUND) out[a.key] = v;
    }
    return out;
  } catch {
    return {};
  }
}

export function saveBest(audience: string, score: number, store: Storage | null = storage()): Record<string, number> {
  const best = loadBest(store);
  if (!(audience in best) || score > best[audience]) best[audience] = score;
  try {
    store?.setItem(STORE_KEY, JSON.stringify(best));
  } catch {
    // full or blocked: nothing to do
  }
  return best;
}
