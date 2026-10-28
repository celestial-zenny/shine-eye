import type { Metadata } from "next";

import { DataNotice } from "@/components/DataNotice";
import { getOfficialLinks } from "@/lib/data";
import { formatDate } from "@/lib/format";

export const revalidate = 60;
export const metadata: Metadata = { title: "Official INEC links" };

export default async function OfficialLinksPage() {
  const links = await getOfficialLinks();
  return (
    <>
      <h1>Official INEC links</h1>
      <p className="explain">
        These are the INEC websites ShineEye treats as genuine. The WhatsApp bot answers &quot;safe&quot; only for
        links on these domains. Anything else that asks for your PVC, NIN, BVN or a payment in INEC&apos;s name should
        be checked first.
      </p>
      {!links.ok ? (
        <DataNotice reason={links.reason} />
      ) : links.data.length === 0 ? (
        <p>No official links have been published yet.</p>
      ) : (
        <ul className="cards">
          {links.data.map((l) => (
            <li key={l.domain} className="card">
              <h2 className="card-title">{l.name}</h2>
              <dl className="facts">
                <dt>Website</dt>
                <dd><a href={l.url} rel="noopener">{l.url.replace(/^https?:\/\//, "")}</a></dd>
                <dt>Covers</dt>
                <dd>{l.include_subdomains ? `${l.domain} and its subdomains` : `${l.domain} only`}</dd>
                <dt>Last confirmed</dt>
                <dd>
                  {l.last_checked
                    ? `${formatDate(l.last_checked)} on INEC's own website`
                    : "Not yet confirmed on INEC's own website"}
                </dd>
              </dl>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
