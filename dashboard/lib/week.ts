// The weekly summary (/week and the picture at /week/image): the last 7 days in Lagos time, counts only.
// No address appears, confirmed or not. Every count goes through the 10-or-more rule, and a day with
// no hunter total is never guessed: the text says "6 of 7 days" instead.

import { countText } from "./trends.ts";

export const WEEK_DAYS = 7;
export const TIP = "INEC never asks you to pay for your PVC, and never asks for your BVN, PIN or OTP.";

export type WeekInput = {
  hunterDays: { day: string; checked: number }[];
  detections: { day: string; detections: number }[];
  /** confirmed_at of every site confirmed as fake (two reviewers); no host. */
  confirmedAt: string[];
};

export type WeekSummary = {
  from: string;
  to: string;
  checked: string;
  /** "7 of 7 days" or "6 of 7 days". */
  checkedDays: string;
  flagged: string;
  confirmed: string;
  hasData: boolean;
};

/** The Lagos calendar day (YYYY-MM-DD) of an instant. */
export function lagosDay(d: Date): string {
  return new Date(d.getTime() + 60 * 60 * 1000).toISOString().slice(0, 10);
}

/** The 7 Lagos days ending today, oldest first. */
export function weekDays(now: Date): string[] {
  const today = lagosDay(now);
  const t = Date.parse(`${today}T00:00:00Z`);
  return Array.from({ length: WEEK_DAYS }, (_, i) => new Date(t - (WEEK_DAYS - 1 - i) * 86400000).toISOString().slice(0, 10));
}

export function summarizeWeek(input: WeekInput, now: Date): WeekSummary {
  const days = weekDays(now);
  const inWeek = new Set(days);
  const hunter = new Map<string, number>();
  for (const r of input.hunterDays) {
    if (inWeek.has(r.day) && Number.isInteger(r.checked) && r.checked >= 0) hunter.set(r.day, r.checked);
  }
  const checked = [...hunter.values()].reduce((a, b) => a + b, 0);
  const flagged = input.detections
    .filter((r) => inWeek.has(r.day) && Number.isInteger(r.detections) && r.detections >= 0)
    .reduce((a, r) => a + r.detections, 0);
  const confirmed = input.confirmedAt.filter((iso) => {
    const t = Date.parse(iso);
    return Number.isFinite(t) && inWeek.has(lagosDay(new Date(t)));
  }).length;
  return {
    from: days[0],
    to: days[days.length - 1],
    checked: hunter.size ? countText(checked) : "no data",
    checkedDays: `${hunter.size} of ${WEEK_DAYS} days`,
    flagged: countText(flagged),
    confirmed: countText(confirmed),
    hasData: hunter.size > 0 || flagged > 0 || confirmed > 0,
  };
}
