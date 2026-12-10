import Link from "next/link";

import { DataNotice } from "@/components/DataNotice";
import { DetectionsChart } from "@/components/DetectionsChart";
import { Domain } from "@/components/Domain";
import { Funnel } from "@/components/Funnel";
import { Specimen } from "@/components/Specimen";
import { ScoreMeter, StatusBadge } from "@/components/StatusBadge";
import { getCounts, getDailyDetections, getLatestDomains, getOfficialLinks } from "@/lib/data";
import { fillDays, formatDateTime } from "@/lib/format";

export const revalidate = 60;

// Compared against when marking a suspect address, most trusted first. Used only if the registry can't be read.
const FALLBACK_OFFICIAL = ["inecnigeria.org", "cvr.inecnigeria.org", "inecelectionresults.ng"];

export default async function OverviewPage() {
  const since = fillDays([], new Date())[0].day;
  const [counts, latest, daily, links] = await Promise.all([
    getCounts(), getLatestDomains(20), getDailyDetections(since), getOfficialLinks(),
  ]);
  const official = links.ok && links.data.length
    ? [...links.data].sort((a, b) => Number(!a.last_checked) - Number(!b.last_checked)).map((l) => l.domain)
    : FALLBACK_OFFICIAL;
  const newest = latest.ok ? latest.data[0] : undefined;

  return (
    <>
      <section className="hero" aria-labelledby="page-title">
        <div className="hero-intro">
          <h1 id="page-title">Fake INEC websites, found and tracked</h1>
          <p className="lede">
            ShineEye watches new website certificates for addresses that imitate INEC, compares suspect pages with the
            real INEC sites, and groups fakes run by the same people. A person reviews every site before anyone asks
            for it to be taken down.
          </p>
          {counts.ok && counts.data?.synced_at && (
            <p className="updated">Last updated {formatDateTime(counts.data?.synced_at)}.</p>
          )}
        </div>
        {newest ? (
          <Specimen domain={newest} official={official} />
        ) : (
          latest.ok && <p className="hero-empty">No suspect address has been flagged yet.</p>
        )}
      </section>

      {!counts.ok ? (
        <DataNotice reason={counts.reason} />
      ) : (
        counts.data && <Funnel counts={counts.data} />
      )}

      {daily.ok && <DetectionsChart days={fillDays(daily.data, new Date())} />}

      <section aria-labelledby="newest-title">
        <h2 id="newest-title">Newest flagged addresses</h2>
        <p className="explain">
          Flagged means ShineEye&apos;s automatic score is 40 or more out of 100, marked by the tick on each bar. That is a
          warning sign, not proof: an address is only called a fake once a team member has reviewed it. Addresses are
          shown with [.] so they can&apos;t be opened by accident.
        </p>
        {!latest.ok ? (
          <DataNotice reason={latest.reason} />
        ) : latest.data.length === 0 ? (
          <p>Nothing flagged yet. New addresses appear here within a minute of the next sync.</p>
        ) : (
          <ol className="register">
            {latest.data.map((d) => (
              <li key={d.domain} className={`register-row status-${d.status}`}>
                <h3 className="register-domain"><Domain host={d.domain} /></h3>
                <p className="register-status"><StatusBadge status={d.status} /></p>
                <p className="register-scores">
                  <ScoreMeter label="Domain score" value={d.domain_score} />
                  <ScoreMeter label="Page risk" value={d.risk_score} />
                </p>
                <p className="register-when">First seen {formatDateTime(d.first_seen)}</p>
                {d.reasons.length > 0 && (
                  <ul className="register-reasons">
                    {d.reasons.slice(0, 3).map((r) => <li key={r}>{r}</li>)}
                  </ul>
                )}
              </li>
            ))}
          </ol>
        )}
        <p>
          See which sites belong together on <Link href="/campaigns" prefetch={false}>Campaigns</Link>, and what
          happened to confirmed fakes on <Link href="/takedowns" prefetch={false}>Takedowns</Link>.
        </p>
      </section>
    </>
  );
}
