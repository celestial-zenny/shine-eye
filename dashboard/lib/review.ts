// The private /review page's data layer. Server only, with no Next.js imports so it can be tested
// on its own. Every request uses the signed-in reviewer's own Supabase Auth token, so the database's
// row level security decides what they may read and do; the dashboard never holds the service key.

export const REQUIRED_CONFIRMATIONS = 2;
export const SESSION_COOKIE = "se_review_session";
export const EMAIL_COOKIE = "se_review_email";

export type ReviewConfig = { url: string; key: string };

export function reviewConfig(env: Record<string, string | undefined> = process.env): ReviewConfig | null {
  const url = env.SUPABASE_URL?.trim();
  const key = env.SUPABASE_ANON_KEY?.trim();
  return url && key ? { url: url.replace(/\/+$/, ""), key } : null;
}

export type ReviewSite = {
  id: number;
  host: string;
  url: string;
  title: string;
  risk_score: number | null;
  scanned_at: string;
  status: string;
  confirmations: number;
};
export type ReviewDomain = { domain: string; domain_score: number; reasons: string[]; first_seen: string };
export type ReviewAction = { id: number; site_id: number; action: "confirm" | "reject"; reviewer: string; created_at: string };
export type Dismissal = { domain: string; dismissed_at: string };
export type CertAlert = { id: number; name: string; kind: "new_name" | "issuer_changed"; issuer: string | null;
  previous_issuer: string | null; seen_at: string };

export type ReviewState =
  | { kind: "signed-out" }
  | { kind: "not-a-reviewer" }
  | { kind: "unavailable" }
  | {
      kind: "reviewer";
      pseudonym: string;
      sites: ReviewSite[];
      domains: ReviewDomain[];
      queued: ReviewAction[];
      dismissals: Dismissal[];
      certAlerts: CertAlert[];
    };

type Fetch = typeof fetch;

function headers(cfg: ReviewConfig, token: string, extra: Record<string, string> = {}) {
  return { apikey: cfg.key, Authorization: `Bearer ${token}`, Accept: "application/json", ...extra };
}

async function rest<T>(cfg: ReviewConfig, token: string, path: string, init: RequestInit = {}, f: Fetch = fetch) {
  const response = await f(`${cfg.url}/rest/v1/${path}`, {
    ...init,
    headers: headers(cfg, token, (init.headers as Record<string, string>) ?? {}),
    cache: "no-store",
    signal: AbortSignal.timeout(10_000),
  });
  if (!response.ok) throw new Error(`${path.split("?")[0]}: HTTP ${response.status}`);
  const text = await response.text();
  return (text ? JSON.parse(text) : null) as T;
}

/** Everything the page shows. Without a token nothing is fetched at all. */
export async function loadReview(cfg: ReviewConfig | null, token: string | undefined, f: Fetch = fetch): Promise<ReviewState> {
  if (!token) return { kind: "signed-out" };
  if (!cfg) return { kind: "unavailable" };
  try {
    const pseudonym = await rest<string | null>(cfg, token, "rpc/reviewer_pseudonym", { method: "POST", body: "{}",
      headers: { "Content-Type": "application/json" } }, f);
    if (!pseudonym) return { kind: "not-a-reviewer" };
    const [sites, domains, queued, dismissals] = await Promise.all([
      rest<ReviewSite[]>(cfg, token,
        "sites?select=id,host,url,title,risk_score,scanned_at,status,confirmations&status=eq.flagged&order=risk_score.desc.nullslast,id", {}, f),
      rest<ReviewDomain[]>(cfg, token,
        "domains?select=domain,domain_score,reasons,first_seen&source=eq.certstream&status=eq.flagged&order=first_seen.desc&limit=200", {}, f),
      rest<ReviewAction[]>(cfg, token, "review_actions?select=id,site_id,action,reviewer,created_at&applied_at=is.null&order=id", {}, f),
      rest<Dismissal[]>(cfg, token, "dismissals?select=domain,dismissed_at&order=dismissed_at.desc&limit=200", {}, f),
    ]);
    // Official-domain certificate alerts (C2). A project without the table yet shows none, not an error.
    const certAlerts = await rest<CertAlert[]>(cfg, token,
      "official_cert_alerts?select=id,name,kind,issuer,previous_issuer,seen_at&order=seen_at.desc&limit=50", {}, f)
      .catch(() => [] as CertAlert[]);
    return { kind: "reviewer", pseudonym, sites, domains, queued, dismissals, certAlerts };
  } catch (error) {
    // An expired token reads as 401: the reviewer signs in again.
    if (String(error).includes("HTTP 401")) return { kind: "signed-out" };
    console.error(`review: ${error}`);
    return { kind: "unavailable" };
  }
}

/** "1 of 2": confirmations the hunter has applied plus those still waiting for its next sync. */
export function progressFor(site: ReviewSite, queued: ReviewAction[], me: string) {
  const waiting = queued.filter((a) => a.site_id === site.id && a.action === "confirm");
  const count = Math.min(REQUIRED_CONFIRMATIONS, site.confirmations + waiting.length);
  return { count, label: `${count} of ${REQUIRED_CONFIRMATIONS}`, mine: waiting.some((a) => a.reviewer === me) };
}

const DOMAIN = /^(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z0-9-]{2,63}$/;
export function cleanDomain(value: unknown): string | null {
  const domain = String(value ?? "").trim().toLowerCase().replace(/\.$/, "");
  return DOMAIN.test(domain) ? domain : null;
}

export function cleanSiteId(value: unknown): number | null {
  const n = Number(value);
  return Number.isSafeInteger(n) && n > 0 ? n : null;
}

const EMAIL = /^[^\s@]{1,64}@[^\s@]{1,190}\.[^\s@]{2,63}$/;
export function cleanEmail(value: unknown): string | null {
  const email = String(value ?? "").trim().toLowerCase();
  return EMAIL.test(email) ? email : null;
}

export function cleanCode(value: unknown): string | null {
  const code = String(value ?? "").replace(/\s+/g, "");
  return /^\d{6,10}$/.test(code) ? code : null;
}

export type CodeResult = "sent" | "busy" | "failed";

/**
 * Ask Supabase Auth to email a one-time code. Only existing accounts get one (no sign-ups).
 * "busy" means the project's email limit was hit (HTTP 429): it is the same for every address, so
 * saying so does not tell anyone whether an address is a reviewer. Any other failure is "failed",
 * which the page reports exactly like "sent".
 */
export async function sendCode(cfg: ReviewConfig, email: string, f: Fetch = fetch): Promise<CodeResult> {
  const response = await f(`${cfg.url}/auth/v1/otp`, {
    method: "POST",
    headers: { apikey: cfg.key, "Content-Type": "application/json" },
    body: JSON.stringify({ email, create_user: false }),
    cache: "no-store",
    signal: AbortSignal.timeout(10_000),
  });
  return response.ok ? "sent" : response.status === 429 ? "busy" : "failed";
}

export type Session = { access_token: string; expires_in: number };

export async function verifyCode(cfg: ReviewConfig, email: string, token: string, f: Fetch = fetch): Promise<Session | null> {
  const response = await f(`${cfg.url}/auth/v1/verify`, {
    method: "POST",
    headers: { apikey: cfg.key, "Content-Type": "application/json" },
    body: JSON.stringify({ type: "email", email, token }),
    cache: "no-store",
    signal: AbortSignal.timeout(10_000),
  });
  if (!response.ok) return null;
  const body = (await response.json()) as Partial<Session>;
  return body.access_token ? { access_token: body.access_token, expires_in: Number(body.expires_in) || 3600 } : null;
}

export async function queueAction(cfg: ReviewConfig, token: string, siteId: number, action: "confirm" | "reject", f: Fetch = fetch) {
  // The database fills in the reviewer's pseudonym and refuses a second confirmation by the same person.
  await rest(cfg, token, "review_actions", {
    method: "POST", body: JSON.stringify({ site_id: siteId, action }),
    headers: { "Content-Type": "application/json", Prefer: "return=minimal" },
  }, f);
}

export async function dismiss(cfg: ReviewConfig, token: string, domain: string, f: Fetch = fetch) {
  // Same as `shineeye hits dismiss --remote`: remember the dismissal, then take it off the dashboard.
  await rest(cfg, token, "dismissals?on_conflict=domain", {
    method: "POST", body: JSON.stringify({ domain, dismissed_at: new Date().toISOString() }),
    headers: { "Content-Type": "application/json", Prefer: "resolution=ignore-duplicates,return=minimal" },
  }, f);
  await rest(cfg, token, `domains?domain=eq.${encodeURIComponent(domain)}&source=eq.certstream`, {
    method: "DELETE", headers: { Prefer: "return=minimal" },
  }, f);
}

export async function restore(cfg: ReviewConfig, token: string, domain: string, f: Fetch = fetch) {
  await rest(cfg, token, `dismissals?domain=eq.${encodeURIComponent(domain)}`, {
    method: "DELETE", headers: { Prefer: "return=minimal" },
  }, f);
}
