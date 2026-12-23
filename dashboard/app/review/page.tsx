import type { Metadata } from "next";
import { cookies } from "next/headers";

import { EMAIL_COOKIE, SESSION_COOKIE, cleanEmail, loadReview, progressFor, reviewConfig } from "@/lib/review";
import { formatDateTime } from "@/lib/format";

import { changeEmail, dismissDomain, requestCode, restoreDomain, reviewSite, signIn, signOut } from "./actions";

// Private and per request: never cached, never indexed, not in the sitemap.
export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Review flags", robots: { index: false, follow: false } };

// Each message says what happened and what to do next. The tone picks its colour: "problem" (red pair),
// "wait" (amber) or "done" (green), the verdict colours used everywhere else on the dashboard.
type Tone = "problem" | "wait" | "done";
const MESSAGES: Record<string, [Tone, string]> = {
  "code-sent": ["done", "If that address is on the reviewers list, a code is on its way. It works once, for a few minutes."],
  "too-many": ["wait", "Too many sign-in emails were sent in the last hour, so none went out. Try again in an hour; codes you already have still work."],
  "bad-email": ["problem", "That doesn't look like an email address. Check it and try again."],
  "bad-code": ["problem", "That code didn't work. A code works once, for a few minutes, and opening the link in the email uses it up. Send a new code and type it in."],
  "start-again": ["problem", "More than 15 minutes passed since the code was sent. Enter your email again for a new code."],
  "signed-in": ["done", "Signed in."],
  "signed-out": ["done", "Signed out."],
  "confirm-queued": ["done", "Your confirmation is saved. The hunter applies it at its next sync (within 10 minutes)."],
  "reject-queued": ["done", "Your rejection is saved. The hunter applies it at its next sync (within 10 minutes)."],
  "already-confirmed": ["problem", "You have already confirmed that site. A second, different reviewer must confirm it."],
  dismissed: ["done", "Dismissed. It is off the dashboard now and stays off after syncs."],
  restored: ["done", "Restored. It comes back at the next sync."],
  failed: ["problem", "That didn't work. Try again; if it keeps failing, sign out and sign in again."],
};

export default async function ReviewPage({ searchParams }: { searchParams: Promise<{ m?: string }> }) {
  const { m } = await searchParams;
  const jar = await cookies();
  const state = await loadReview(reviewConfig(), jar.get(SESSION_COOKIE)?.value);
  const message = m ? MESSAGES[m] : undefined;
  // The address a code was sent to (an httpOnly cookie, 15 minutes). It decides which step is open.
  const sentTo = cleanEmail(jar.get(EMAIL_COOKIE)?.value);

  return (
    <>
      <h1>Review flags</h1>
      {message && <p className={`review-message review-message-${message[0]}`} role="status">{message[1]}</p>}

      {state.kind === "signed-out" && (
        <section className="signin" aria-labelledby="signin-title">
          <h2 id="signin-title">Sign in to review</h2>
          <p className="explain">
            For ShineEye reviewers only. Enter the email the team lead added, and we email you a one-time code.
            Nothing else is stored.
          </p>
          <ol className="signin-steps">
            <li className="signin-step" data-state={sentTo ? "done" : "current"} aria-current={sentTo ? undefined : "step"}>
              <h3>Your email</h3>
              {sentTo ? (
                <div className="signin-done">
                  <p>Code sent to <strong className="signin-address">{sentTo}</strong><span className="visually-hidden"> (step done)</span></p>
                  <form action={changeEmail}><button type="submit" className="link-button">Use a different email</button></form>
                </div>
              ) : (
                <form action={requestCode} className="signin-form">
                  <label htmlFor="email">Email address</label>
                  <div className="signin-row">
                    <input id="email" name="email" type="email" autoComplete="email" required />
                    <button type="submit" className="signin-primary">Email me a code</button>
                  </div>
                </form>
              )}
            </li>
            <li className="signin-step" data-state={sentTo ? "current" : "waiting"} aria-current={sentTo ? "step" : undefined}>
              <h3>The code from the email</h3>
              {sentTo ? (
                <>
                  <form action={signIn} className="signin-form">
                    <label htmlFor="code">Code</label>
                    <p className="signin-hint" id="code-hint">
                      Type the code from the email. Don&rsquo;t open the link in it: that uses the code up.
                    </p>
                    <div className="signin-row">
                      <input id="code" name="code" className="signin-code" inputMode="numeric" autoComplete="one-time-code"
                             pattern="[0-9 ]{6,12}" aria-describedby="code-hint" required autoFocus />
                      <button type="submit" className="signin-primary">Sign in</button>
                    </div>
                  </form>
                  <form action={requestCode} className="signin-resend">
                    <input type="hidden" name="email" value={sentTo} />
                    No email after a minute? Check spam, then{" "}
                    <button type="submit" className="link-button">send a new code</button>.
                  </form>
                </>
              ) : (
                <p className="explain">Opens once the email is on its way.</p>
              )}
            </li>
          </ol>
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
