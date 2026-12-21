import type { Metadata } from "next";
import { cookies } from "next/headers";

import { SESSION_COOKIE, loadReview, progressFor, reviewConfig } from "@/lib/review";
import { formatDateTime } from "@/lib/format";

import { dismissDomain, requestCode, restoreDomain, reviewSite, signIn, signOut } from "./actions";

// Private and per request: never cached, never indexed, not in the sitemap.
export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Review flags", robots: { index: false, follow: false } };

const MESSAGES: Record<string, string> = {
  "code-sent": "If that address belongs to a reviewer, a sign-in code is on its way. It works for a few minutes.",
  "bad-email": "That does not look like an email address.",
  "bad-code": "That code did not work. Ask for a new one.",
  "signed-in": "Signed in.",
  "signed-out": "Signed out.",
  "confirm-queued": "Your confirmation is saved. The hunter applies it at its next sync (within 10 minutes).",
  "reject-queued": "Your rejection is saved. The hunter applies it at its next sync (within 10 minutes).",
  "already-confirmed": "You have already confirmed that site. A second, different reviewer must confirm it.",
  dismissed: "Dismissed. It is off the dashboard now and stays off after syncs.",
  restored: "Restored. It comes back at the next sync.",
  failed: "That did not work. Try again, or sign in again.",
};

export default async function ReviewPage({ searchParams }: { searchParams: Promise<{ m?: string }> }) {
  const { m } = await searchParams;
  const jar = await cookies();
  const state = await loadReview(reviewConfig(), jar.get(SESSION_COOKIE)?.value);
  const message = m && MESSAGES[m];

  return (
    <>
      <h1>Review flags</h1>
      {message && <p className="review-message" role="status">{message}</p>}

      {state.kind === "signed-out" && (
        <section aria-labelledby="signin-title">
          <h2 id="signin-title">Sign in</h2>
          <p className="explain">For ShineEye reviewers only. We email you a one-time code; nothing else is stored.</p>
          <form action={requestCode} className="review-form">
            <label htmlFor="email">Email</label>
            <input id="email" name="email" type="email" autoComplete="email" required />
            <button type="submit">Email me a code</button>
          </form>
          <form action={signIn} className="review-form">
            <label htmlFor="code">Code from the email</label>
            <input id="code" name="code" inputMode="numeric" autoComplete="one-time-code" required />
            <button type="submit">Sign in</button>
          </form>
        </section>
      )}

      {state.kind === "not-a-reviewer" && (
        <section>
          <p>This account is not on the reviewers list. Ask the team lead to add you.</p>
          <form action={signOut}><button type="submit">Sign out</button></form>
        </section>
      )}

      {state.kind === "unavailable" && <p>The review data could not be loaded. Try again in a minute.</p>}

      {state.kind === "reviewer" && (
        <>
          <p className="explain">
            Signed in as reviewer <strong>{state.pseudonym}</strong>. A site counts as a confirmed fake only after two
            different reviewers confirm it. Any one reviewer can reject it. Every decision goes into the evidence
            ledger under your pseudonym, never your name.
          </p>
          <form action={signOut}><button type="submit">Sign out</button></form>

          <section aria-labelledby="sites-title">
            <h2 id="sites-title">Scanned sites waiting for review ({state.sites.length})</h2>
            {state.sites.length === 0 ? <p>Nothing waiting.</p> : (
              <ol className="register">
                {state.sites.map((site) => {
                  const p = progressFor(site, state.queued, state.pseudonym);
                  return (
                    <li key={site.id} className="review-item">
                      <h3 translate="no">{site.host}</h3>
                      <p>Site #{site.id}, risk {site.risk_score ?? "?"}, scanned {formatDateTime(site.scanned_at)}.
                        Confirmations: <strong>{p.label}</strong>{p.mine && " (one is yours)"}.</p>
                      {site.title && <p className="explain">Page title: {site.title}</p>}
                      <SuspectLink url={site.url} />
                      <form action={reviewSite} className="review-buttons">
                        <input type="hidden" name="site" value={site.id} />
                        <button type="submit" name="action" value="confirm" disabled={p.mine}>Confirm fake</button>
                        <button type="submit" name="action" value="reject">Reject: not a fake</button>
                      </form>
                    </li>
                  );
                })}
              </ol>
            )}
          </section>

          <section aria-labelledby="domains-title">
            <h2 id="domains-title">Addresses from the certificate feed ({state.domains.length})</h2>
            <p className="explain">Dismiss an address that is not a fake. Look it up first; open it only through the warning.</p>
            {state.domains.length === 0 ? <p>None flagged.</p> : (
              <ol className="register">
                {state.domains.map((d) => (
                  <li key={d.domain} className="review-item">
                    <h3 translate="no">{d.domain}</h3>
                    <p>Score {d.domain_score}, first seen {formatDateTime(d.first_seen)}.</p>
                    {d.reasons.length > 0 && <ul className="register-reasons">{d.reasons.map((r) => <li key={r}>{r}</li>)}</ul>}
                    <SuspectLink url={`https://${d.domain}/`} />
                    <form action={dismissDomain} className="review-buttons">
                      <input type="hidden" name="domain" value={d.domain} />
                      <button type="submit">Dismiss: not a fake</button>
                    </form>
                  </li>
                ))}
              </ol>
            )}
          </section>

          <section aria-labelledby="certs-title">
            <h2 id="certs-title">Certificates for official INEC names ({state.certAlerts.length})</h2>
            <p>
              From public certificate logs only: a name under an INEC domain that is not on the official list, or a
              change of the company that issued its certificate. Often innocent (a new INEC service, a new certificate
              provider). If it looks wrong, tell INEC at iccc@inec.gov.ng with the name and time below.{" "}
              <strong>Never open, resolve or test the address.</strong>
            </p>
            {state.certAlerts.length === 0 ? <p>No alerts.</p> : (
              <ul className="review-dismissed">
                {state.certAlerts.map((a) => (
                  <li key={a.id}>
                    <span translate="no">{a.name.replaceAll(".", "[.]")}</span>:{" "}
                    {a.kind === "new_name"
                      ? `new name, issuer ${a.issuer ?? "not given by the feed"}`
                      : `issuer changed from ${a.previous_issuer} to ${a.issuer}`}
                    , {formatDateTime(a.seen_at)}
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section aria-labelledby="dismissed-title">
            <h2 id="dismissed-title">Dismissed ({state.dismissals.length})</h2>
            {state.dismissals.length === 0 ? <p>Nothing dismissed.</p> : (
              <ul className="review-dismissed">
                {state.dismissals.map((d) => (
                  <li key={d.domain}>
                    <span translate="no">{d.domain}</span>, {formatDateTime(d.dismissed_at)}
                    <form action={restoreDomain}>
                      <input type="hidden" name="domain" value={d.domain} />
                      <button type="submit">Restore</button>
                    </form>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </>
      )}
    </>
  );
}

/** A suspect page is never a plain link: the reviewer first reads a warning. */
function SuspectLink({ url }: { url: string }) {
  if (!url) return null;
  return (
    <details className="review-open">
      <summary>Open this site</summary>
      <p>
        This may be a scam page. Open it in a browser you don&apos;t mind, never type anything into it, and
        close it when you have seen enough. The address is <code translate="no">{url}</code>.
      </p>
      <a href={url} target="_blank" rel="noopener noreferrer nofollow" referrerPolicy="no-referrer">Open it anyway</a>
    </details>
  );
}
