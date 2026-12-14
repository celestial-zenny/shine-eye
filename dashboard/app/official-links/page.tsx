import type { Metadata } from "next";

import { DataNotice } from "@/components/DataNotice";
import { getOfficialLinks } from "@/lib/data";
import { formatDate } from "@/lib/format";
import { canonical } from "@/lib/site";

export const revalidate = 60;
export const metadata: Metadata = {
  title: "Official INEC websites: the real addresses",
  description:
    "The genuine INEC web addresses, including the CVR voter registration portal and the results viewing " +
    "portal. Check a link against this list before you enter your PVC, NIN or BVN details.",
  alternates: canonical("/official-links"),
};

export default async function OfficialLinksPage() {
  const links = await getOfficialLinks();
  return (
    <>
      <h1>Official INEC websites</h1>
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
        <ul className="registry">
          {links.data.map((l) => (
            <li key={l.domain}>
              <h2 className="registry-domain" translate="no">
                <a href={l.url} rel="noopener">{l.url.replace(/^https?:\/\//, "")}</a>
              </h2>
              <p className="registry-name">{l.name}</p>
              <dl className="facts">
                <dt>Covers</dt>
                <dd>{l.include_subdomains ? `${l.domain} and its subdomains` : `${l.domain} only`}</dd>
                <dt>Last confirmed</dt>
                <dd>
                  {l.last_checked
                    ? `${formatDate(l.last_checked)}, on INEC's own website`
                    : <span className="unconfirmed">Not yet confirmed on INEC&apos;s own website</span>}
                </dd>
              </dl>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
