import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { DataNotice } from "@/components/DataNotice";
import { SiteCard } from "@/components/SiteCard";
import { getCampaign } from "@/lib/data";
import { formatDate, plural } from "@/lib/format";

export const revalidate = 60;

type Props = { params: Promise<{ id: string }> };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { id } = await params;
  return { title: `Campaign ${id.toUpperCase()}` };
}

export default async function CampaignPage({ params }: Props) {
  const id = (await params).id.toUpperCase();
  if (!/^C\d{1,9}$/.test(id)) notFound();
  const result = await getCampaign(id);
  if (!result.ok) {
    return (<><h1>Campaign {id}</h1><DataNotice reason={result.reason} /></>);
  }
  if (!result.data) notFound();
  const { campaign, sites } = result.data;

  return (
    <>
      <p><Link href="/campaigns" prefetch={false}>All campaigns</Link></p>
      <h1>Campaign {campaign.id}</h1>
      <p className="meta">
        <span>{plural(campaign.site_count, "site")}</span>
        <span>Confidence <strong>{campaign.confidence}</strong>/100</span>
        <span>First seen {formatDate(campaign.first_seen)}, last seen {formatDate(campaign.last_seen)}</span>
      </p>

      <h2>Why these sites are grouped</h2>
      <ul>
        {campaign.reasons.map((r) => <li key={r}>{r}</li>)}
      </ul>

      <h2>Sites</h2>
      {sites.length === 0 ? (
        <p>No sites are linked to this campaign any more.</p>
      ) : (
        <ul className="cards grid-2">
          {sites.map((s) => (
            <li key={s.id}><SiteCard site={s} /></li>
          ))}
        </ul>
      )}

      {campaign.links.length > 0 && (
        <details>
          <summary>Links between sites ({campaign.links.length})</summary>
          <ul>
            {campaign.links.map((l) => (
              <li key={`${l.a}-${l.b}`}>
                Site #{l.a} and site #{l.b}, confidence {l.confidence}: {l.signals.join("; ")}
              </li>
            ))}
          </ul>
        </details>
      )}
    </>
  );
}
