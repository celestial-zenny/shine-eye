import type { Metadata } from "next";
import Link from "next/link";

import { DataNotice } from "@/components/DataNotice";
import { Domain } from "@/components/Domain";
import { ScoreMeter } from "@/components/StatusBadge";
import { getCampaigns } from "@/lib/data";
import { formatDate, plural } from "@/lib/format";
import { canonical } from "@/lib/site";

export const revalidate = 60;
export const metadata: Metadata = {
  title: "Fake INEC website campaigns",
  description:
    "Fake INEC websites grouped by the phishing kit they share: the same favicon, script or page structure, " +
    "with the evidence that links them.",
  alternates: canonical("/campaigns"),
};

export default async function CampaignsPage() {
  const campaigns = await getCampaigns();
  return (
    <>
      <h1>Campaigns</h1>
      <p className="explain">
        Scam operators put one phishing kit on many domains and only change the wording. ShineEye groups sites that
        share a kit&apos;s fingerprint: the same favicon, the same script, or the same page structure. Anything also
        found on INEC&apos;s real pages is ignored, because every clone copies those. Confidence (0 to 100) is the
        weakest member&apos;s strongest link, so one loosely matched site lowers it.
      </p>
      {!campaigns.ok ? (
        <DataNotice reason={campaigns.reason} />
      ) : campaigns.data.length === 0 ? (
        <p>No campaigns yet: no two scanned sites share a kit. Campaigns appear here once they do.</p>
      ) : (
        <ul className="campaigns">
          {campaigns.data.map((c) => {
            const hosts = [...new Set(c.sites.map((s) => s.host))];  // unreviewed hosts arrive masked
            return (
              <li key={c.id} className="campaign">
                <div className="campaign-head">
                  <h2><Link href={`/campaigns/${c.id}`} prefetch={false}>Campaign {c.id}</Link></h2>
                  <ScoreMeter label="Confidence" value={c.confidence} />
                </div>
                <p className="campaign-span">
                  {plural(c.site_count, "site")}, seen from {formatDate(c.first_seen)} to {formatDate(c.last_seen)}
                </p>
                <ul className="kit" aria-label={`Sites in campaign ${c.id}`}>
                  {hosts.slice(0, 5).map((h) => <li key={h}><Domain host={h} /></li>)}
                  {hosts.length > 5 && <li className="kit-more">and {hosts.length - 5} more</li>}
                </ul>
                <h3 className="signals-title">What they share</h3>
                <ul className="signals">
                  {c.reasons.slice(0, 4).map((r) => <li key={r}>{r}</li>)}
                </ul>
              </li>
            );
          })}
        </ul>
      )}
    </>
  );
}
