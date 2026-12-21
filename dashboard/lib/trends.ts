// "What people are checking": weekly counts from the WhatsApp bot. Counts only, never messages.
// A count under 10 is stored as null and shown as "fewer than 10". This file re-checks that too.

export const K_MIN = 10;

export type TrendRow = { week: string; kind: "category" | "verdict"; key: string; count: number | null };

export const CATEGORY_LABELS: Record<string, string> = {
  asks_for_money: "Asks for money",
  asks_for_personal_data: "Asks for BVN, NIN, PIN or OTP",
  promises_cash_or_jobs: "Promises cash or jobs",
  fake_portal_link: "Fake INEC portal link",
  forward_to_groups: "\u201cForward to 10 groups\u201d",
  fake_announcement: "Fake INEC announcement",
};

export const VERDICT_LABELS: Record<string, string> = {
  DANGEROUS: "Dangerous",
  SUSPICIOUS: "Suspicious",
  SAFE: "Safe",
  MATCHES_INEC: "Matches an INEC statement",
  NO_SIGNS: "No warning signs found",
};

export type TrendLine = { key: string; label: string; count: number | null; text: string };
export type TrendWeek = { week: string; categories: TrendLine[]; verdicts: TrendLine[] };

/** The text shown for one count: the number when it is 10 or more, otherwise "fewer than 10". */
export function countText(count: number | null | undefined): string {
  return typeof count === "number" && Number.isInteger(count) && count >= K_MIN
    ? count.toLocaleString("en-NG")
    : `fewer than ${K_MIN}`;
}

function line(labels: Record<string, string>, key: string, count: number | null | undefined): TrendLine {
  const safe = typeof count === "number" && Number.isInteger(count) && count >= K_MIN ? count : null;
  return { key, label: labels[key], count: safe, text: countText(safe) };
}

/** Rows -> weeks, newest first. Every category is listed each week, in a fixed order; unknown keys are dropped. */
export function shapeTrends(rows: TrendRow[], maxWeeks = 6): TrendWeek[] {
  const byWeek = new Map<string, Map<string, number | null>>();
  for (const r of rows) {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(r.week)) continue;
    const labels = r.kind === "category" ? CATEGORY_LABELS : r.kind === "verdict" ? VERDICT_LABELS : null;
    if (!labels || !(r.key in labels)) continue;
    if (!byWeek.has(r.week)) byWeek.set(r.week, new Map());
    byWeek.get(r.week)!.set(`${r.kind}:${r.key}`, r.count);
  }
  return [...byWeek.keys()].sort().reverse().slice(0, maxWeeks).map((week) => {
    const m = byWeek.get(week)!;
    return {
      week,
      categories: Object.keys(CATEGORY_LABELS).map((k) => line(CATEGORY_LABELS, k, m.get(`category:${k}`))),
      verdicts: Object.keys(VERDICT_LABELS)
        .filter((k) => m.has(`verdict:${k}`))
        .map((k) => line(VERDICT_LABELS, k, m.get(`verdict:${k}`))),
    };
  });
}
