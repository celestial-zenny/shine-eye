import type { Metadata } from "next";
import Link from "next/link";

import { DataNotice } from "@/components/DataNotice";
import { Domain, SuspectUrl } from "@/components/Domain";
import { fileUrl, getTakedowns, type Site } from "@/lib/data";
import { formatDate } from "@/lib/format";
import { canonical } from "@/lib/site";

export const revalidate = 60;
export const metadata: Metadata = {
  title: "Fake INEC website takedowns",
  description:
    "Fake INEC websites confirmed by a person, reported to their registrar or host, and taken down, " +
    "with the evidence pack for each.",
  alternates: canonical("/takedowns"),
};

// The order a confirmed fake moves through.
const STAGES = [
  { status: "confirmed", title: "Confirmed fake", meaning: "A team member reviewed the site and confirmed it imitates INEC. The evidence pack is being prepared or checked." },
  { status: "reported", title: "Reported for takedown", meaning: "The evidence pack has been sent by hand to the registrar or host. Waiting for them to act." },
  { status: "down", title: "Taken down", meaning: "The site no longer loads." },
] as const;

export default async function TakedownsPage() {
  const sites = await getTakedowns();
  return (
    <>
      <h1 className="page-title">Takedowns</h1>
      <p className="explain">
        Every site here was confirmed as a fake by a ShineEye team member. For each one we build an evidence pack
        (screenshot, registration and hosting details, kit fingerprint and where to report it) and send the reports
        by hand. Nothing is sent automatically.
      </p>
      {!sites.ok ? (
        <DataNotice reason={sites.reason} />
      ) : sites.data.length === 0 ? (
        <p>No confirmed fakes yet. Sites appear here once a team member confirms one.</p>
      ) : (
        STAGES.map((stage) => {
          const rows = sites.data.filter((s) => s.status === stage.status);
          return (
            <section key={stage.status} className={`stage stage-${stage.status}`} aria-labelledby={`stage-${stage.status}`}>
              <h2 id={`stage-${stage.status}`} className="stage-head">
                {stage.title} <span className="count">{rows.length}</span>
              </h2>
              <p className="stage-meaning">{stage.meaning}</p>
              {rows.length === 0 ? (
                <p className="stage-empty">No sites at this stage.</p>
              ) : (
                <ul className="register">
                  {rows.map((s) => <TakedownRow key={s.id} site={s} />)}
                </ul>
              )}
            </section>
          );
        })
      )}
    </>
  );
}

function TakedownRow({ site: s }: { site: Site }) {
  return (
    <li className="register-row takedown-row">
      <h3 className="register-domain"><Domain host={s.host} /></h3>
      <dl className="facts">
        <dt>Address</dt>
        <dd><SuspectUrl url={s.url} /></dd>
        <dt>Confirmed</dt>
        <dd>{formatDate(s.confirmed_at)}</dd>
        <dt>Last update</dt>
        <dd>{formatDate(s.status_updated_at)}</dd>
        {s.campaign_id && (
          <>
            <dt>Campaign</dt>
            <dd><Link href={`/campaigns/${s.campaign_id}`} prefetch={false}>Campaign {s.campaign_id}</Link></dd>
          </>
        )}
        <dt>Evidence pack</dt>
        <dd>
          {s.pack_path ? (
            <>
              <a href={fileUrl(s.pack_path)}>{s.pack_id ?? "Evidence pack"} (PDF)</a>{" "}
              <span className="hash">SHA-256 {s.pack_sha256?.slice(0, 16)}…</span>
            </>
          ) : (
            "not built yet"
          )}
        </dd>
      </dl>
    </li>
  );
}
