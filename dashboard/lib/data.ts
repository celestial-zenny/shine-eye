// Reads the dashboard tables from Supabase's REST API on the server only.
// The anon key never reaches the browser, and it can only SELECT (row level security). It reads the
// public views: an address nobody has confirmed as fake comes back masked (ine•••.org).

import { connection } from "next/server";

import { type DayCount, type HunterDay, type Status, storageUrl } from "./format";

export const REVALIDATE_SECONDS = 60;

export type Load<T> = { ok: true; data: T } | { ok: false; reason: "unconfigured" | "unavailable" };

export type Counts = { flagged: number; confirmed: number; campaigns: number; taken_down: number; synced_at: string | null };

export type Domain = {
  domain: string;
  masked: boolean;
  score_band: "medium" | "high";
  domain_score: number;
  risk_score: number | null;
  reasons: string[];
  source: "certstream" | "scan";
  status: Status;
  first_seen: string;
};

export type CampaignLink = { a: number; b: number; confidence: number; signals: string[] };

export type Campaign = {
  id: string;
  confidence: number;
  site_count: number;
  reasons: string[];
  links: CampaignLink[];
  first_seen: string;
  last_seen: string;
};

export type Site = {
  id: number;
  host: string;
  masked: boolean;
  url: string;
  title: string;
  risk_score: number | null;
  scanned_at: string;
  campaign_id: string | null;
  status: Status;
  confirmed_at: string | null;
  status_updated_at: string | null;
  pack_id: string | null;
  pack_path: string | null;
  pack_sha256: string | null;
  screenshot_path: string | null;
  thumbnail_path: string | null;
  screenshot_sha256: string | null;
  html_hash: string;
  html_tag_count: number;
  script_hashes: string[];
  style_hashes: string[];
  favicon_hash: number | null;
  form_fields: string[];
  form_actions: string[];
};

export type OfficialLink = { domain: string; name: string; url: string; include_subdomains: boolean; last_checked: string | null };

function config() {
  const url = process.env.SUPABASE_URL?.trim();
  const key = process.env.SUPABASE_ANON_KEY?.trim();
  return url && key ? { url: url.replace(/\/+$/, ""), key } : null;
}

async function get<T>(query: string): Promise<Load<T>> {
  const cfg = config();
  if (!cfg) {
    // The Docker image is built without the anon key, which only arrives at run time. Without this,
    // `next build` would save every page as "not configured" and serve that to the first visitor
    // after each deploy. Waiting for a request makes the page render with the run-time settings.
    await connection();
    if (!config()) return { ok: false, reason: "unconfigured" };
    return get(query);
  }
  try {
    const response = await fetch(`${cfg.url}/rest/v1/${query}`, {
      // New sb_publishable_ keys are not JWTs and go in the apikey header only.
      headers: cfg.key.startsWith("sb_")
        ? { apikey: cfg.key, Accept: "application/json" }
        : { apikey: cfg.key, Authorization: `Bearer ${cfg.key}`, Accept: "application/json" },
      next: { revalidate: REVALIDATE_SECONDS },
      signal: AbortSignal.timeout(10_000),
    });
    if (!response.ok) {
      console.error(`supabase ${query.split("?")[0]}: HTTP ${response.status}`);
      return { ok: false, reason: "unavailable" };
    }
    return { ok: true, data: (await response.json()) as T };
  } catch (error) {
    console.error(`supabase ${query.split("?")[0]}: ${error}`);
    return { ok: false, reason: "unavailable" };
  }
}

function map<T, U>(load: Load<T>, fn: (data: T) => U): Load<U> {
  return load.ok ? { ok: true, data: fn(load.data) } : load;
}

/** Public URL of a file in the evidence bucket. */
export function fileUrl(path: string): string {
  return storageUrl(config()?.url ?? "", path);
}

export async function getCounts(): Promise<Load<Counts | null>> {
  return map(await get<Counts[]>("dashboard_counts?select=*"), (rows) => rows[0] ?? null);
}

export function getLatestDomains(limit = 20) {
  return get<Domain[]>(`public_domains?select=*&order=first_seen.desc&limit=${limit}`);
}

export function getDailyDetections(since: string) {
  return get<DayCount[]>(`detections_daily?select=day,detections&day=gte.${since}&order=day`);
}

export async function getCampaigns(): Promise<Load<(Campaign & { sites: Pick<Site, "host" | "masked">[] })[]>> {
  const [campaigns, sites] = await Promise.all([
    get<Campaign[]>("campaigns?select=*&order=site_count.desc,confidence.desc,id"),
    get<Pick<Site, "host" | "masked" | "campaign_id">[]>("public_sites?select=host,masked,campaign_id&campaign_id=not.is.null&order=id"),
  ]);
  if (!campaigns.ok) return campaigns;
  if (!sites.ok) return sites;
  return {
    ok: true,
    data: campaigns.data.map((c) => ({ ...c, sites: sites.data.filter((s) => s.campaign_id === c.id) })),
  };
}

export async function getCampaign(id: string): Promise<Load<{ campaign: Campaign; sites: Site[] } | null>> {
  const [campaign, sites] = await Promise.all([
    get<Campaign[]>(`campaigns?select=*&id=eq.${encodeURIComponent(id)}`),
    get<Site[]>(`public_sites?select=*&campaign_id=eq.${encodeURIComponent(id)}&order=id`),
  ]);
  if (!campaign.ok) return campaign;
  if (!sites.ok) return sites;
  return { ok: true, data: campaign.data[0] ? { campaign: campaign.data[0], sites: sites.data } : null };
}

export function getTakedowns() {
  return get<Site[]>("public_sites?select=*&status=in.(confirmed,reported,down)&order=status_updated_at.desc.nullslast,id.desc");
}

export function getOfficialLinks() {
  return get<OfficialLink[]>("official_links?select=*&order=name");
}

export type LedgerCheckpoint = {
  seq: number; entry_hash: string; ts: string; key_id: string; signature: string; public_key: string | null;
};

/** The newest signed ledger checkpoint, or null when none is published. */
export async function getLatestCheckpoint(): Promise<Load<LedgerCheckpoint | null>> {
  return map(await get<LedgerCheckpoint[]>("ledger_checkpoints?select=*&order=seq.desc&limit=1"), (r) => r[0] ?? null);
}

/** The hunter's daily totals, newest first. A project without the hunter_daily table yet reads as unavailable. */
export function getHunterDays() {
  return get<HunterDay[]>("hunter_daily?select=day,checked,top_score,last_seen&order=day.desc&limit=8");
}

/** Weekly "what people are checking" counts from the bot, newest weeks first. Counts under 10 are null. */
export function getCheckTrends() {
  return get<import("./trends").TrendRow[]>("check_trends?select=week,kind,key,count&order=week.desc&limit=200");
}

export type TrainerResult = { lesson_id: string; answered: number | null; percent_right: number | null };

/** Per-lesson quiz results; under 10 answers both are null. */
export function getTrainerResults() {
  return get<TrainerResult[]>("trainer_results?select=lesson_id,answered,percent_right");
}

/** Reviewed-flag counts for /accuracy; every count under 10 comes back null. */
export async function getAccuracyCounts() {
  return map(await get<import("./accuracy").AccuracyCounts[]>("accuracy_counts?select=*"), (rows) => rows[0] ?? null);
}

/** What the weekly summary needs: daily totals and the confirmation times of confirmed fakes. No hosts. */
export async function getWeekData(since: string) {
  const [hunterDays, detections, confirmed] = await Promise.all([
    getHunterDays(),
    getDailyDetections(since),
    get<{ confirmed_at: string | null }[]>(
      `public_sites?select=confirmed_at&status=in.(confirmed,reported,down)&confirmed_at=gte.${since}`,
    ),
  ]);
  if (!detections.ok) return detections;
  return {
    ok: true as const,
    data: {
      hunterDays: hunterDays.ok ? hunterDays.data : [],
      detections: detections.data,
      confirmedAt: confirmed.ok ? confirmed.data.map((r) => r.confirmed_at).filter((x): x is string => !!x) : [],
    },
  };
}
