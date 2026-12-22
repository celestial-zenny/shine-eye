import type { Metadata } from "next";

import { DataNotice } from "@/components/DataNotice";
import { getWeekData } from "@/lib/data";
import { formatDate } from "@/lib/format";
import { canonical } from "@/lib/site";
import { summarizeWeek, TIP, weekDays } from "@/lib/week";

export const revalidate = 3600;
export const metadata: Metadata = {
  title: "This week",
  description:
    "ShineEye's last 7 days in numbers, with a picture ready to post. Counts only: no website address is shown, " +
    "and any count under 10 appears as \u201cfewer than 10\u201d.",
  alternates: canonical("/week"),
};

export default async function WeekPage() {
  const now = new Date();
  const load = await getWeekData(weekDays(now)[0]);
  const s = summarizeWeek(load.ok ? load.data : { hunterDays: [], detections: [], confirmedAt: [] }, now);
  const alt =
    `ShineEye this week, ${formatDate(s.from)} to ${formatDate(s.to)}: ` +
    (s.hasData
      ? `${s.checked} new website addresses checked (${s.checkedDays}), ${s.flagged} flagged as possible fake INEC ` +
        `sites, ${s.confirmed} confirmed fake by two reviewers. `
      : "no data yet. ") +
    TIP;
  return (
    <>
      <h1>This week</h1>
      <p className="explain">
        The last 7 days ({formatDate(s.from)} to {formatDate(s.to)}, Lagos time), as a picture to post on WhatsApp
        status or Instagram. It shows counts only, never a website address, and any count under 10 appears as
        &ldquo;fewer than 10&rdquo;. If the hunter missed a day, the picture says so instead of guessing.
      </p>
      {!load.ok && <DataNotice reason={load.reason} />}
      <table className="trends">
        <caption>The last 7 days</caption>
        <tbody>
          <tr><th scope="row">New website addresses checked</th><td>{s.checked} <span className="tour-small">({s.checkedDays})</span></td></tr>
          <tr><th scope="row">Flagged as possible fake INEC sites</th><td>{s.flagged}</td></tr>
          <tr><th scope="row">Confirmed fake by two reviewers</th><td>{s.confirmed}</td></tr>
        </tbody>
      </table>
      <p><a href="/week/image" download="shineeye-this-week.png">Download the picture (PNG, 1080 by 1350)</a></p>
      {/* eslint-disable-next-line @next/next/no-img-element -- a generated PNG from this site, no optimisation needed */}
      <img src="/week/image" alt={alt} width={540} height={675} className="week-picture" />
    </>
  );
}
