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
