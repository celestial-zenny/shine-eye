import Link from "next/link";

import { DataNotice } from "@/components/DataNotice";
import { DetectionsChart } from "@/components/DetectionsChart";
import { Domain } from "@/components/Domain";
import { Funnel } from "@/components/Funnel";
import { Specimen } from "@/components/Specimen";
import { StatsStrip } from "@/components/StatsStrip";
import { ScoreMeter, StatusBadge } from "@/components/StatusBadge";
import { getCounts, getDailyDetections, getHunterDays, getLatestDomains, getOfficialLinks } from "@/lib/data";
import { fillDays, formatDateTime } from "@/lib/format";
import { pickSpecimen } from "@/lib/specimen";

export const revalidate = 60;

// Compared against when marking a suspect address, most trusted first. Used only if the registry can't be read.
const FALLBACK_OFFICIAL = ["inecnigeria.org", "cvr.inecnigeria.org", "inecelectionresults.ng"];

export default async function OverviewPage() {
  const since = fillDays([], new Date())[0].day;
  const [counts, latest, daily, links, hunter] = await Promise.all([
    getCounts(), getLatestDomains(20), getDailyDetections(since), getOfficialLinks(), getHunterDays(),
  ]);
  const official = links.ok && links.data.length
    ? [...links.data].sort((a, b) => Number(!a.last_checked) - Number(!b.last_checked)).map((l) => l.domain)
    : FALLBACK_OFFICIAL;
  // Only a confirmed fake is shown by name; until there is one, the comb shows a labelled made-up address.
  const specimen = latest.ok ? pickSpecimen(latest.data) : undefined;

  return (
    <>
      <section className="hero" aria-labelledby="page-title">
        <div className="hero-intro">
          <h1 id="page-title">Fake INEC websites, caught letter by letter</h1>
          <p className="lede">
            Scammers copy INEC&apos;s web address and change one letter, then ask for your PVC details, BVN or a
            &quot;processing fee&quot;. ShineEye spots these addresses as soon as they appear, shows exactly what was
            changed, and tracks each fake until it is taken down.
          </p>
          {counts.ok && counts.data?.synced_at && (
            <p className="updated">Last updated {formatDateTime(counts.data?.synced_at)}.</p>
          )}
        </div>
        {specimen && (!specimen.example || latest.ok && latest.data.length > 0) ? (
          <Specimen domain={specimen.row} official={official} example={specimen.example} />
        ) : (
          latest.ok && (
            <div className="hero-empty" role="status">
              <p className="hero-empty-title">No suspect address has been flagged yet.</p>
              <p>
                ShineEye reads the public logs of new HTTPS certificates and scores every new address for how closely
                it copies INEC&apos;s. So far none has scored 40 or more out of 100, the level at which an address is
                flagged for review.
              </p>
              <p>
                Fake sites tend to appear when voter registration, PVC collection or INEC recruitment opens. If one is
                set up, it shows here after the next sync, which runs every 10 minutes. Until then, the checks below
                work on any link you&apos;re sent.
              </p>
            </div>
          )
        )}
      </section>

      {hunter.ok && <StatsStrip days={hunter.data} now={new Date()} />}

      <section className="checks" aria-labelledby="checks-title">
        <h2 id="checks-title">How to tell a real INEC website</h2>
        <ul className="checks-list">
          <li>
            <h3>Is the address on INEC&apos;s list?</h3>
            <p>
              INEC&apos;s websites are{" "}
              {official.slice(0, 3).map((d, i, all) => (
                <span key={d}>
                  <span className="genuine-domain" translate="no">{d}</span>
                  {i < all.length - 2 ? ", " : i === all.length - 2 ? " and " : ""}
                </span>
              ))}
              . The full list is on <Link href="/official-links" prefetch={false}>Official INEC websites</Link>.
            </p>
          </li>
          <li>
            <h3>Read it one letter at a time</h3>
            <p>
              Fakes swap 1 for i or 0 for o, add a hyphen or a word, or end in .online or .xyz instead of .org.
            </p>
          </li>
          <li>
            <h3>INEC never asks you to pay</h3>
            <p>Registration, PVC collection and INEC recruitment are free. A page asking for a fee is a scam.</p>
          </li>
          <li>
            <h3>Keep your BVN, PIN and OTP to yourself</h3>
            <p>No election page needs your bank details, PIN, OTP or password.</p>
          </li>
        </ul>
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
          warning sign, not proof: an address is only called a fake once a team member has reviewed it. Until then only
          its first three letters and its ending are shown (ine•••.org), because it may be someone&apos;s ordinary
          website. Confirmed fakes are shown with [.] so they can&apos;t be opened by accident.
        </p>
        {!latest.ok ? (
          <DataNotice reason={latest.reason} />
        ) : latest.data.length === 0 ? (
          <p>Nothing flagged yet. A new address appears here within about 10 minutes of being flagged.</p>
        ) : (
          <ol className="register">
            {latest.data.map((d) => (
              <li key={d.domain} className={`register-row status-${d.status}`}>
                <h3 className="register-domain"><Domain host={d.domain} masked={d.masked} /></h3>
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

      <section className="process" aria-labelledby="process-title">
        <h2 id="process-title">How ShineEye finds a fake</h2>
        <ol className="process-steps">
          <li>
            <h3>Watch new addresses</h3>
            <p>Every new HTTPS certificate is published in public logs. ShineEye reads them and scores each address for how closely it imitates INEC.</p>
          </li>
          <li>
            <h3>Compare the page</h3>
            <p>Flagged pages are opened in a locked-down browser that never types or submits anything, and compared with INEC&apos;s real pages.</p>
          </li>
          <li>
            <h3>Link the copies</h3>
            <p>Sites built from the same phishing kit are grouped into one campaign, so a whole operation can be reported at once.</p>
          </li>
          <li>
            <h3>A person decides</h3>
            <p>A team member reviews each site. Only confirmed fakes get an evidence pack, which is sent by hand to the registrar or host.</p>
          </li>
        </ol>
      </section>
    </>
  );
}
