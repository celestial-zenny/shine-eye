import type { Metadata } from "next";

import { DataNotice } from "@/components/DataNotice";
import { FROZEN, shapeFrozen, shapeLive } from "@/lib/accuracy";
import { getAccuracyCounts, getCounts } from "@/lib/data";
import { canonical } from "@/lib/site";
import { countText } from "@/lib/trends";

export const revalidate = 60;
export const metadata: Metadata = {
  title: "How accurate is ShineEye?",
  description:
    "ShineEye's results on frozen test sets, with their margins of error, and how many of its live flags reviewers " +
    "have confirmed or dismissed. Counts only: no address is named here, and any count under 10 is shown as " +
    "\u201cfewer than 10\u201d.",
  alternates: canonical("/accuracy"),
};

export default async function AccuracyPage() {
  const [live, counts] = await Promise.all([getAccuracyCounts(), getCounts()]);
  const view = live.ok ? shapeLive(live.data) : null;
  const lines = shapeFrozen();
  return (
    <>
      <h1>How accurate is ShineEye?</h1>
      <p className="explain">
        Two kinds of numbers are on this page. The first are results on fixed test sets that we built and then froze,
        so anyone can rerun them and get the same answer. The second come from the live system: how many of the
        addresses ShineEye flagged a person has since checked, and what they decided. Neither is a promise about the
        next fake. Every flag is checked by a person before anything is done about it, and a site is called fake only
        after two reviewers agree.
      </p>

      <section aria-labelledby="live">
        <h2 id="live">Live flags checked by reviewers</h2>
        {!live.ok ? (
          <DataNotice reason={live.reason} />
        ) : (
          <>
            <table className="trends">
              <caption>Flagged addresses a reviewer has decided on</caption>
              <thead>
                <tr><th scope="col">Decision</th><th scope="col">Addresses</th></tr>
              </thead>
              <tbody>
                <tr><th scope="row">Confirmed fake (two reviewers)</th><td>{view!.confirmed}</td></tr>
                <tr><th scope="row">Dismissed as a false alarm</th><td>{view!.dismissed}</td></tr>
                <tr><th scope="row">All reviewed</th><td>{view!.reviewed}</td></tr>
                {counts.ok && counts.data && (
                  <tr><th scope="row">Flagged in total, reviewed or not</th><td>{countText(counts.data.flagged)}</td></tr>
                )}
              </tbody>
            </table>
            {view!.precision ? (
              <p>
                Of the flags reviewed so far, <strong>{view!.precision.text}</strong> were confirmed as fakes. With this
                few reviews the true figure could be anywhere from {view!.precision.range} (a 95% Wilson interval).
              </p>
            ) : (
              <p>
                Fewer than 10 flags have been reviewed so far, which is too few to give a live precision figure. It
                appears here once 10 or more have been reviewed.
              </p>
            )}
          </>
        )}
      </section>

      <section aria-labelledby="frozen">
        <h2 id="frozen">Results on frozen test sets</h2>
        <p>
          An address is flagged when its score is {FROZEN.threshold} or more. <em>Precision</em> is how many flags were
          right. <em>Recall</em> is how many of the fakes or scams were caught. The range after each figure is its 95%
          Wilson interval: the sets are small, so read the range before the headline number. The examples are made up
          or collected for testing and were never tuned against after being frozen.
        </p>
        <div className="table-scroll" role="region" aria-labelledby="frozen-caption" tabIndex={0}>
          <table className="accuracy">
            <caption id="frozen-caption">ShineEye on each frozen test set (from eval/run_eval.py)</caption>
            <thead>
              <tr>
                <th scope="col">Test set</th>
                <th scope="col">Examples</th>
                <th scope="col">Precision</th>
                <th scope="col">Recall</th>
                <th scope="col">False alarms</th>
                <th scope="col">Missed</th>
              </tr>
            </thead>
            <tbody>
              {lines.map((l) => (
                <tr key={l.key}>
                  <th scope="row">
                    {l.label}
                    <span className="accuracy-about">{l.about}</span>
                  </th>
                  <td>{l.n}</td>
                  <td>{l.precision}<span className="accuracy-range">{l.precisionRange}</span></td>
                  <td>{l.recall}<span className="accuracy-range">{l.recallRange}</span></td>
                  <td>{l.falseAlarms}</td>
                  <td>{l.missed}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section aria-labelledby="limits">
        <h2 id="limits">Known limits</h2>
        <ul className="explain">
          <li>
            The test sets are small and mostly synthetic. They show what the rules do on the kinds of fakes we have
            seen, not how they will do on a new trick.
          </li>
          <li>
            The website checks above use the address only. A fake on an address that looks ordinary will be missed
            unless someone sends it in and the page is scanned.
          </li>
          <li>
            The live counts include only decisions that reach this dashboard. When reviewers reject a scanned site, that
            decision stays in ShineEye&apos;s own database and the address still counts as unreviewed here. Rejections
            are not counted as false alarms, so the live figure may look better than it is.
          </li>
          <li>
            Flags nobody has looked at yet are not in the live figure. If reviewers fall behind, the figure describes
            only the flags they reached first.
          </li>
          <li>
            Message checks are tested with page scanning off. On WhatsApp the bot can also scan a linked page, which
            these numbers do not measure.
          </li>
        </ul>
        <p>
          The test sets, the scoring code and the full results, including every miss and false alarm, are in the
          project&apos;s public repository under <code>eval/</code>.
        </p>
      </section>
    </>
  );
}
