import type { Metadata } from "next";

import { DataNotice } from "@/components/DataNotice";
import { getCheckTrends } from "@/lib/data";
import { formatDate } from "@/lib/format";
import { canonical } from "@/lib/site";
import { shapeTrends } from "@/lib/trends";

export const revalidate = 60;
export const metadata: Metadata = {
  title: "What people are checking",
  description:
    "Weekly counts of the kinds of election scam messages people sent to ShineEye on WhatsApp. Counts only: " +
    "no message, link or phone number is ever published, and any count under 10 is shown as \u201cfewer than 10\u201d.",
  alternates: canonical("/trends"),
};

export default async function TrendsPage() {
  const load = await getCheckTrends();
  const weeks = load.ok ? shapeTrends(load.data) : [];
  return (
    <>
      <h1>What people are checking</h1>
      <p className="explain">
        These are the kinds of scam messages people forwarded to ShineEye on WhatsApp each week. It is only what
        people sent to ShineEye, not every scam going round, so a rise can mean more scams or more people checking.
        We publish counts, never the messages, links, pictures or phone numbers. Any count under 10 is shown as
        &ldquo;fewer than 10&rdquo; so that no small group of people can be picked out.
      </p>

      {!load.ok ? (
        <DataNotice reason={load.reason} />
      ) : weeks.length === 0 ? (
        <p>Nothing to show yet. Counts appear here after the first week in which people check messages.</p>
      ) : (
        weeks.map((w, i) => (
          <section key={w.week} aria-labelledby={`week-${w.week}`}>
            <h2 id={`week-${w.week}`}>
              {i === 0 ? "Latest week" : "Week"} starting {formatDate(w.week)}
            </h2>
            <table className="trends">
              <caption>Messages by kind of scam (one message can show several kinds)</caption>
              <thead>
                <tr><th scope="col">Kind of scam</th><th scope="col">Messages</th></tr>
              </thead>
              <tbody>
                {w.categories.map((c) => (
                  <tr key={c.key}><th scope="row">{c.label}</th><td>{c.text}</td></tr>
                ))}
              </tbody>
            </table>
            {w.verdicts.length > 0 && (
              <table className="trends">
                <caption>Messages by ShineEye&apos;s answer</caption>
                <thead>
                  <tr><th scope="col">Answer</th><th scope="col">Messages</th></tr>
                </thead>
                <tbody>
                  {w.verdicts.map((v) => (
                    <tr key={v.key}><th scope="row">{v.label}</th><td>{v.text}</td></tr>
                  ))}
                </tbody>
              </table>
            )}
          </section>
        ))
      )}

      <section aria-labelledby="how-trends">
        <h2 id="how-trends">How these numbers are made</h2>
        <p>
          When the bot checks a message it notes which warning signs it found (for example, asking for a BVN or a
          payment). It keeps a count per sign per day and nothing else about the message. Once a week the counts are
          added up; any total under 10 is replaced with &ldquo;fewer than 10&rdquo; before it leaves the bot, and the
          database refuses to store a number under 10 at all.
        </p>
      </section>
    </>
  );
}
