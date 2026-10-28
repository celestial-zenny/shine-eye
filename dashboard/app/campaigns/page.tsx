import type { Metadata } from "next";
import Link from "next/link";

import { DataNotice } from "@/components/DataNotice";
import { Domain } from "@/components/Domain";
import { getCampaigns } from "@/lib/data";
import { formatDate, plural } from "@/lib/format";

export const revalidate = 60;
export const metadata: Metadata = { title: "Campaigns" };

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
        <p>No campaigns yet: no two scanned sites share a kit.</p>
      ) : (
        <ul className="cards grid-2">
          {campaigns.data.map((c) => {
            const hosts = [...new Set(c.sites.map((s) => s.host))];
            return (
              <li key={c.id} className="card">
                <h2 className="card-title">
                  <Link href={`/campaigns/${c.id}`} prefetch={false}>Campaign {c.id}</Link>
                </h2>
                <p className="meta">
                  <span>{plural(c.site_count, "site")}</span>
                  <span>Confidence <strong>{c.confidence}</strong>/100</span>
                  <span>{formatDate(c.first_seen)} to {formatDate(c.last_seen)}</span>
                </p>
                <p className="meta">Shared signals:</p>
                <ul className="reasons">
                  {c.reasons.slice(0, 4).map((r) => <li key={r}>{r}</li>)}
                </ul>
                <p className="meta">
                  Sites:{" "}
                  {hosts.slice(0, 4).map((h, i) => (
                    <span key={h}>{i > 0 && ", "}<Domain host={h} /></span>
                  ))}
                  {hosts.length > 4 && ` and ${hosts.length - 4} more`}
                </p>
              </li>
            );
          })}
        </ul>
      )}
    </>
  );
}
