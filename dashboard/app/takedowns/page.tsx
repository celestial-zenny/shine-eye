import type { Metadata } from "next";
import Link from "next/link";

import { DataNotice } from "@/components/DataNotice";
import { Domain, SuspectUrl } from "@/components/Domain";
import { StatusBadge } from "@/components/StatusBadge";
import { fileUrl, getTakedowns } from "@/lib/data";
import { formatDate } from "@/lib/format";

export const revalidate = 60;
export const metadata: Metadata = { title: "Takedowns" };

export default async function TakedownsPage() {
  const sites = await getTakedowns();
  return (
    <>
      <h1>Takedowns</h1>
      <p className="explain">
        Every site here was confirmed as a fake by a ShineEye team member. For each one we build an evidence pack
        (screenshot, registration and hosting details, kit fingerprint and where to report it) and send the reports
        by hand. Nothing is sent automatically.
      </p>
      {!sites.ok ? (
        <DataNotice reason={sites.reason} />
      ) : sites.data.length === 0 ? (
        <p>No confirmed fakes yet.</p>
      ) : (
        <>
          <p className="meta">
            {(["confirmed", "reported", "down"] as const).map((s) => (
              <span key={s}><StatusBadge status={s} /> {sites.data.filter((x) => x.status === s).length}</span>
            ))}
          </p>
          <ul className="cards">
            {sites.data.map((s) => (
              <li key={s.id} className="card">
                <h2 className="card-title"><Domain host={s.host} /></h2>
                <p className="meta"><StatusBadge status={s.status} /></p>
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
                      <dd><Link href={`/campaigns/${s.campaign_id}`} prefetch={false}>{s.campaign_id}</Link></dd>
                    </>
                  )}
                  <dt>Evidence pack</dt>
                  <dd>
                    {s.pack_path ? (
                      <>
                        <a href={fileUrl(s.pack_path)}>
                          {s.pack_id ?? "Evidence pack"} (PDF)
                        </a>{" "}
                        <span className="hash">SHA-256 {s.pack_sha256?.slice(0, 16)}…</span>
                      </>
                    ) : (
                      "not built yet"
                    )}
                  </dd>
                </dl>
              </li>
            ))}
          </ul>
        </>
      )}
    </>
  );
}
