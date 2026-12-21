// Pure helpers shared by the pages. No imports, so `npm test` can run them under plain Node.

export type Status = "flagged" | "confirmed" | "reported" | "down";

export const STATUS_LABELS: Record<Status, string> = {
  flagged: "Flagged (automatic, not reviewed)",
  confirmed: "Confirmed fake",
  reported: "Reported for takedown",
  down: "Taken down",
};

const LAGOS = "Africa/Lagos";

export function formatDate(iso: string | null | undefined): string {
  if (!iso) return "–";
  return new Intl.DateTimeFormat("en-GB", { timeZone: LAGOS, day: "numeric", month: "short", year: "numeric" })
    .format(new Date(iso));
}

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return "–";
  const text = new Intl.DateTimeFormat("en-GB", {
    timeZone: LAGOS, day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit",
  }).format(new Date(iso));
  return `${text} WAT`;
}

/** Labels split at dots, so a domain can be shown defanged (`inec-pvc[.]xyz`) but read out normally. */
export function domainParts(host: string): string[] {
  return host.split(".");
}

/** Host and path of a suspect URL, without the scheme, so it is never a usable link. */
export function hostAndPath(url: string): { host: string; path: string } {
  const match = /^[a-z][a-z0-9+.-]*:\/\/([^/?#]*)([^?#]*)/i.exec(url.trim());
  if (!match) return { host: url, path: "" };
  const path = match[2] === "/" ? "" : match[2];
  return { host: match[1].toLowerCase(), path };
}

/** https://wa.me/<digits>, or null if the configured number is not a plausible international number. */
export function whatsappLink(number: string | undefined): string | null {
  const digits = (number ?? "").replace(/[\s+()-]/g, "");
  return /^[1-9]\d{7,14}$/.test(digits) ? `https://wa.me/${digits}` : null;
}

/** t.me link for a Telegram bot username ("@ShineEyeBot" or "ShineEyeBot"); null unless it is a valid bot name. */
export function telegramLink(username: string | undefined): string | null {
  const name = (username ?? "").trim().replace(/^@/, "");
  return /^[A-Za-z][A-Za-z0-9_]{3,30}bot$/i.test(name) ? `https://t.me/${name}` : null;
}

export function storageUrl(base: string, path: string): string {
  return `${base.replace(/\/+$/, "")}/storage/v1/object/public/evidence/${path.split("/").map(encodeURIComponent).join("/")}`;
}

export type DayCount = { day: string; detections: number };

/** The last `days` calendar days in Lagos ending today, with zeros where nothing was detected. */
export function fillDays(rows: DayCount[], today: Date, days = 30): DayCount[] {
  const byDay = new Map(rows.map((r) => [r.day, r.detections]));
  const lagosToday = new Intl.DateTimeFormat("en-CA", { timeZone: LAGOS }).format(today); // YYYY-MM-DD
  const end = Date.parse(`${lagosToday}T00:00:00Z`);
  const out: DayCount[] = [];
  for (let i = days - 1; i >= 0; i--) {
    const day = new Date(end - i * 86_400_000).toISOString().slice(0, 10);
    out.push({ day, detections: byDay.get(day) ?? 0 });
  }
  return out;
}

export function shortDay(day: string): string {
  return new Intl.DateTimeFormat("en-GB", { timeZone: "UTC", day: "numeric", month: "short" })
    .format(new Date(`${day}T00:00:00Z`));
}

export function plural(n: number, one: string, many = `${one}s`): string {
  return `${n.toLocaleString("en-GB")} ${n === 1 ? one : many}`;
}

// ---- Comparing a suspect domain with the genuine INEC domains -------------------------------
// Used to mark, on the overview, which characters of a suspect address are forged. This is a
// visual explanation computed here, not part of ShineEye's score.

export type Mark = "same" | "changed" | "added" | "borrowed";
export type Segment = { text: string; mark: Mark };
export type Swap = { fake: string; real: string }; // "" on one side means added or missing
/** One column of a letter-by-letter comparison: a character of the real address over one of the fake. */
export type Pair = { fake: string; real: string; mark: "same" | "changed" | "added" | "missing" };

export type Comparison =
  | { kind: "lookalike"; genuine: string; segments: Segment[]; swaps: Swap[]; pairs: Pair[] }
  | { kind: "borrowed"; genuine: string; name: string; segments: Segment[] }
  | { kind: "none"; segments: Segment[] };

function pushSegment(out: Segment[], text: string, mark: Mark) {
  const last = out[out.length - 1];
  if (last && last.mark === mark) last.text += text;
  else out.push({ text, mark });
}

/** Edit script from `real` to `fake`, as marked segments of `fake` plus the list of swaps. */
export function editScript(fake: string, real: string): { distance: number; segments: Segment[]; swaps: Swap[]; pairs: Pair[] } {
  const rows = fake.length + 1;
  const cols = real.length + 1;
  const d: number[][] = Array.from({ length: rows }, (_, i) => Array.from({ length: cols }, (_, j) => (i === 0 ? j : j === 0 ? i : 0)));
  for (let i = 1; i < rows; i++) {
    for (let j = 1; j < cols; j++) {
      const cost = fake[i - 1] === real[j - 1] ? 0 : 1;
      d[i][j] = Math.min(d[i - 1][j - 1] + cost, d[i - 1][j] + 1, d[i][j - 1] + 1);
    }
  }
  const ops: { fake: string; real: string; mark: Mark }[] = [];
  let i = fake.length;
  let j = real.length;
  while (i > 0 || j > 0) {
    if (i > 0 && j > 0 && fake[i - 1] === real[j - 1] && d[i][j] === d[i - 1][j - 1]) {
      ops.push({ fake: fake[i - 1], real: real[j - 1], mark: "same" }); i--; j--;
    } else if (i > 0 && j > 0 && d[i][j] === d[i - 1][j - 1] + 1) {
      ops.push({ fake: fake[i - 1], real: real[j - 1], mark: "changed" }); i--; j--;
    } else if (i > 0 && d[i][j] === d[i - 1][j] + 1) {
      ops.push({ fake: fake[i - 1], real: "", mark: "added" }); i--;
    } else {
      ops.push({ fake: "", real: real[j - 1], mark: "changed" }); j--; // a letter of the real domain left out
    }
  }
  ops.reverse();
  const segments: Segment[] = [];
  const swaps: Swap[] = [];
  const pairs: Pair[] = [];
  for (const op of ops) {
    if (op.fake) pushSegment(segments, op.fake, op.mark);
    if (op.mark !== "same") swaps.push({ fake: op.fake, real: op.real });
    pairs.push({ fake: op.fake, real: op.real, mark: op.fake ? op.mark as Pair["mark"] : "missing" });
  }
  return { distance: d[fake.length][real.length], segments, swaps, pairs };
}

/** Names of INEC's own sites that a scammer might copy into an address, longest first. */
function brandNames(official: string[]): { name: string; domain: string }[] {
  const names = official.flatMap((domain) =>
    domain.split(".").slice(0, -1).filter((label) => label.length >= 4).map((name) => ({ name, domain })),
  );
  if (official.length && !names.some((n) => n.name === "inec")) names.push({ name: "inec", domain: official[0] });
  return names.sort((a, b) => b.name.length - a.name.length);
}

/**
 * How a suspect host relates to the genuine domains (listed most trusted first):
 * - lookalike: a few characters away from a genuine domain (1necnigeria.org), with those characters marked;
 * - borrowed: contains the name of a genuine site (cvr-inecnigeria.online), with that name marked;
 * - none: neither.
 */
export function compareToOfficial(host: string, official: string[]): Comparison {
  const fake = host.toLowerCase();
  let best: ({ genuine: string } & ReturnType<typeof editScript>) | null = null;
  for (const genuine of official) {
    if (genuine === fake) continue;
    const script = editScript(fake, genuine);
    if (!best || script.distance < best.distance) best = { genuine, ...script };
  }
  if (best && best.distance <= 3 && best.distance * 4 <= best.genuine.length) {
    return { kind: "lookalike", genuine: best.genuine, segments: best.segments, swaps: best.swaps, pairs: best.pairs };
  }
  for (const { name, domain } of brandNames(official)) {
    const at = fake.indexOf(name);
    if (at === -1) continue;
    const segments: Segment[] = [];
    if (at > 0) segments.push({ text: fake.slice(0, at), mark: "same" });
    segments.push({ text: name, mark: "borrowed" });
    if (at + name.length < fake.length) segments.push({ text: fake.slice(at + name.length), mark: "same" });
    return { kind: "borrowed", genuine: domain, name, segments };
  }
  return { kind: "none", segments: [{ text: fake, mark: "same" }] };
}

// ---- Stats strip: the hunter's daily totals -------------------------------------------------

export type HunterDay = { day: string; checked: number; top_score: number; last_seen: string };

export type HunterSummary = {
  latest: HunterDay;
  isToday: boolean;
  weekChecked: number;
  lastSeen: string;
  /** The hunter has not reported for longer than a couple of syncs. */
  stale: boolean;
};

export const STALE_AFTER_MINUTES = 30;

/** Totals for the strip, or null when the hunter has never reported. `rows` may come in any order. */
export function summarizeHunter(rows: HunterDay[], now: Date): HunterSummary | null {
  if (!rows.length) return null;
  const sorted = [...rows].sort((a, b) => b.day.localeCompare(a.day));
  const latest = sorted[0];
  const lagosToday = new Intl.DateTimeFormat("en-CA", { timeZone: LAGOS }).format(now);
  const weekStart = new Date(Date.parse(`${lagosToday}T00:00:00Z`) - 6 * 86_400_000).toISOString().slice(0, 10);
  const lastSeen = sorted.map((r) => r.last_seen).reduce((a, b) => (Date.parse(a) >= Date.parse(b) ? a : b));
  return {
    latest,
    isToday: latest.day === lagosToday,
    weekChecked: sorted.filter((r) => r.day >= weekStart).reduce((sum, r) => sum + r.checked, 0),
    lastSeen,
    stale: now.getTime() - Date.parse(lastSeen) > STALE_AFTER_MINUTES * 60_000,
  };
}

export function formatTime(iso: string): string {
  const text = new Intl.DateTimeFormat("en-GB", { timeZone: LAGOS, hour: "2-digit", minute: "2-digit" })
    .format(new Date(iso));
  return `${text} WAT`;
}
