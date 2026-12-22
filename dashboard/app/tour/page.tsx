import type { Metadata } from "next";
import Link from "next/link";

import { canonical } from "@/lib/site";
import { BOT_EXAMPLE, maskLikeDashboard, TOUR_DOMAIN, tourScore, tourSteps } from "@/lib/tour";

export const metadata: Metadata = {
  title: "Tour: how ShineEye works",
  description:
    "Six short steps through ShineEye on one made-up address: from a new certificate to a voter's check. " +
    "Everything on this page is invented.",
  alternates: canonical("/tour"),
};

const CAMPAIGN = [TOUR_DOMAIN, "inec-pvc-collect.example", "pvc-inecportal.example"];

function Picture({ id }: { id: string }) {
  const score = tourScore();
  switch (id) {
    case "certificate":
      return (
        <pre className="tour-log" aria-label="Made-up certificate log entry">
{`logged   2026-12-21 09:14 UTC
name     ${TOUR_DOMAIN}
issuer   a free certificate authority
seen by  ShineEye hunter, 40 seconds later`}
        </pre>
      );
    case "score":
      return (
        <div className="tour-card">
          <p className="tour-big">{score.score}<span> / 100</span></p>
          <p><strong>{score.title}</strong></p>
          <ul>{score.reasons.map((r) => <li key={r}>{r}</li>)}</ul>
        </div>
      );
    case "review":
      return (
        <div className="tour-card">
          <p className="tour-mono">{maskLikeDashboard(TOUR_DOMAIN)}</p>
          <p>Confirmed by <strong>1 of 2</strong> reviewers. Still masked in public.</p>
        </div>
      );
    case "campaign":
      return (
        <div className="tour-card">
          <p><strong>Campaign C1</strong>: same page layout, same icon, same host</p>
          <ul className="tour-mono">{CAMPAIGN.map((d) => <li key={d}>{d}</li>)}</ul>
        </div>
      );
    case "takedown":
      return (
        <div className="tour-card">
          <p><strong>Evidence pack</strong></p>
          <ul>
            <li>Screenshot, with its SHA-256 hash</li>
            <li>Why it was flagged, and who reviewed it (as R1 and R2)</li>
            <li>The registrar and host to report it to</li>
            <li>Ledger entry, signed in the next daily checkpoint</li>
          </ul>
        </div>
      );
    case "voter":
      return (
        <div className="tour-chat">
          <p className="tour-bubble tour-bubble-in"><span className="visually-hidden">Message forwarded: </span>{BOT_EXAMPLE.message}</p>
          <div className="tour-bubble tour-bubble-out">
            <span className="visually-hidden">ShineEye replies: </span>
            <p><strong>{BOT_EXAMPLE.reply[0]}</strong></p>
            <ul>{BOT_EXAMPLE.reply.slice(1, -2).map((l) => <li key={l}>{l}</li>)}</ul>
            <p>{BOT_EXAMPLE.reply[BOT_EXAMPLE.reply.length - 2]}</p>
            <p className="tour-small">{BOT_EXAMPLE.reply[BOT_EXAMPLE.reply.length - 1]}</p>
          </div>
        </div>
      );
    default:
      return null;
  }
}

export default function TourPage() {
  const steps = tourSteps();
  return (
    <>
      <h1>How ShineEye works, in six steps</h1>
      <p className="explain">
        This tour follows one fake INEC address from the moment it appears to the moment a voter checks it.
        <strong> Everything here is made up</strong>: the address ends in <code>.example</code>, a name reserved so
        it can never be a real website. The score and the bot&apos;s answer come from ShineEye&apos;s real code.
        There is no sound and nothing moves; go at your own pace.
      </p>

      <nav aria-label="Tour steps" className="tour-nav">
        <ol>
          {steps.map((s) => (
            <li key={s.id}><a href={`#${s.id}`}>{s.title}</a></li>
          ))}
        </ol>
      </nav>

      {steps.map((s, i) => (
        <section key={s.id} id={s.id} className="tour-step" aria-labelledby={`${s.id}-h`} tabIndex={-1}>
          <p className="tour-count">Step {i + 1} of {steps.length}</p>
          <h2 id={`${s.id}-h`}>{s.title}</h2>
          <figure className="tour-figure">
            <Picture id={s.id} />
            <figcaption>{s.caption}</figcaption>
          </figure>
          {s.body.map((p) => <p key={p}>{p}</p>)}
          <p className="tour-links">
            {s.link && <><Link href={s.link.href} prefetch={false}>{s.link.label}</Link>{" · "}</>}
            {i + 1 < steps.length
              ? <a href={`#${steps[i + 1].id}`}>Next: {steps[i + 1].title}</a>
              : <Link href="/" prefetch={false}>Back to the dashboard</Link>}
          </p>
        </section>
      ))}
    </>
  );
}
