// The /accuracy page: frozen test-set results (written by eval/run_eval.py, counts only) and live review
// counts from Supabase (the accuracy_counts view, which never gives a count under 10).

import frozen from "./accuracy.json" with { type: "json" };
import { countText, K_MIN } from "./trends.ts";

export type Interval = [number, number];

export type FrozenSet = {
  key: string;
  label: string;
  file: string;
  about: string;
  n: number;
  tp: number;
  fp: number;
  fn: number;
  tn: number;
  precision: number | null;
  precision_ci: Interval | null;
  recall: number | null;
  recall_ci: Interval | null;
  baseline?: { precision: number | null; recall: number | null; fp: number };
};

export type AccuracyCounts = {
  confirmed: number | null;
  dismissed: number | null;
  reviewed: number | null;
  precision_k: number | null;
};

export const FROZEN = frozen as { threshold: number; sets: FrozenSet[] };

/** Wilson score interval (95%) for k successes out of n. Null when n is 0 or the input is not a count. */
export function wilson(k: number, n: number, z = 1.96): Interval | null {
  if (!Number.isInteger(k) || !Number.isInteger(n) || n <= 0 || k < 0 || k > n) return null;
  const p = k / n;
  const denom = 1 + (z * z) / n;
  const centre = (p + (z * z) / (2 * n)) / denom;
  const half = (z * Math.sqrt((p * (1 - p)) / n + (z * z) / (4 * n * n))) / denom;
  return [Math.max(0, centre - half), Math.min(1, centre + half)];
}

/** 0.9429 -> "94%"; 0.9996 -> "99.9%". One decimal near the ends, rounded towards 50% there, so a figure that
 * is not 100% (or 0%) never shows as one. */
export function pct(x: number | null | undefined): string {
  if (typeof x !== "number" || !Number.isFinite(x)) return "not measured";
  const v = x * 100;
  const text = v > 99 && v < 100 ? (Math.floor(v * 10) / 10).toFixed(1)
    : v > 0 && v < 1 ? (Math.ceil(v * 10) / 10).toFixed(1)
    : Math.round(v).toString();
  return `${text}%`;
}

export function rangeText(ci: Interval | null | undefined): string {
  return ci ? `${pct(ci[0])} to ${pct(ci[1])}` : "";
}

export type FrozenLine = {
  key: string;
  label: string;
  about: string;
  file: string;
  n: number;
  precision: string;
  precisionRange: string;
  recall: string;
  recallRange: string;
  falseAlarms: string;
  missed: string;
};

export function shapeFrozen(data: typeof FROZEN = FROZEN): FrozenLine[] {
  return data.sets.map((s) => ({
    key: s.key,
    label: s.label,
    about: s.about,
    file: s.file,
    n: s.n,
    precision: pct(s.precision),
    precisionRange: rangeText(s.precision_ci),
    recall: pct(s.recall),
    recallRange: rangeText(s.recall_ci),
    falseAlarms: `${s.fp} of ${s.fp + s.tn}`,
    missed: `${s.fn} of ${s.tp + s.fn}`,
  }));
}

export type LiveView = {
  confirmed: string;
  dismissed: string;
  reviewed: string;
  /** Null until 10 or more flags have been reviewed. */
  precision: { text: string; range: string } | null;
};

/** The live counts as shown: every count under 10 as "fewer than 10", precision only from 10 reviewed flags. */
export function shapeLive(row: AccuracyCounts | null | undefined): LiveView {
  const n = row?.reviewed;
  const k = row?.precision_k;
  const ready = typeof n === "number" && Number.isInteger(n) && n >= K_MIN && typeof k === "number" && k >= 0 && k <= n;
  const ci = ready ? wilson(k, n) : null;
  return {
    confirmed: countText(row?.confirmed),
    dismissed: countText(row?.dismissed),
    reviewed: countText(row?.reviewed),
    precision: ready && ci ? { text: pct(k / n), range: rangeText(ci) } : null,
  };
}
