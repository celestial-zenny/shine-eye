import Link from "next/link";

import { DataNotice } from "@/components/DataNotice";
import { DetectionsChart } from "@/components/DetectionsChart";
import { Domain } from "@/components/Domain";
import { Score, StatusBadge } from "@/components/StatusBadge";
import { getCounts, getDailyDetections, getLatestDomains } from "@/lib/data";
import { fillDays, formatDateTime } from "@/lib/format";

export const revalidate = 60;

export default async function OverviewPage() {
  const since = fillDays([], new Date())[0].day;
  const [counts, latest, daily] = await Promise.all([getCounts(), getLatestDomains(20), getDailyDetections(since)]);

  return (
    <>
      <h1>Fake INEC websites, found and tracked</h1>
      <p className="explain">
        ShineEye watches new website certificates for domains that imitate INEC, checks suspect pages against the real
        INEC sites, and groups fakes run by the same operators. A person reviews every site before a takedown request.
      </p>

      {!counts.ok ? (
        <DataNotice reason={counts.reason} />
      ) : (
        <>
          <ul className="stats" aria-label="Totals">
            <Stat value={counts.data?.flagged} label="Flagged domains" />
            <Stat value={counts.data?.confirmed} label="Confirmed fakes" />
            <Stat value={counts.data?.campaigns} label="Campaigns" />
            <Stat value={counts.data?.taken_down} label="Taken down" />
          </ul>
          <p className="updated">Last updated {formatDateTime(counts.data?.synced_at)}.</p>
        </>
      )}

      {daily.ok && <DetectionsChart days={fillDays(daily.data, new Date())} />}

      <h2>Newest flagged domains</h2>
      <p className="explain">
        Flagged means ShineEye&apos;s automatic score is 40 or more out of 100. That is a warning sign, not proof: a
        flagged domain is only called a fake once a team member has reviewed it. Domains are shown with [.] so they
        cannot be opened by accident.
      </p>
      {!latest.ok ? (
        <DataNotice reason={latest.reason} />
      ) : latest.data.length === 0 ? (
        <p>Nothing flagged yet.</p>
      ) : (
        <ol className="cards">
          {latest.data.map((d) => (
            <li key={d.domain} className="card">
              <h3 className="card-title"><Domain host={d.domain} /></h3>
              <p className="meta">
                <StatusBadge status={d.status} />
                <Score label="Domain score" value={d.domain_score} />
                <Score label="Page risk" value={d.risk_score} />
                <span>First seen {formatDateTime(d.first_seen)}</span>
              </p>
              {d.reasons.length > 0 && (
                <ul className="reasons">
                  {d.reasons.slice(0, 3).map((r) => <li key={r}>{r}</li>)}
                </ul>
              )}
            </li>
          ))}
        </ol>
      )}
      <p>
        See which sites belong together on <Link href="/campaigns" prefetch={false}>Campaigns</Link>, and what happened to confirmed
        fakes on <Link href="/takedowns" prefetch={false}>Takedowns</Link>.
      </p>
    </>
  );
}

function Stat({ value, label }: { value: number | undefined; label: string }) {
  return (
    <li className="stat">
      <span className="stat-value">{(value ?? 0).toLocaleString("en-GB")}</span>{" "}
      <span className="stat-label">{label}</span>
    </li>
  );
}
