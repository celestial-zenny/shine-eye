import { ImageResponse } from "next/og";

import { getWeekData } from "@/lib/data";
import { formatDate } from "@/lib/format";
import { siteUrl } from "@/lib/site";
import { summarizeWeek, TIP, weekDays } from "@/lib/week";

// The weekly picture for posting (1080 x 1350, portrait). Counts only: no address is ever drawn, and
// every count follows the 10-or-more rule. No outside fonts or images are loaded.
export const revalidate = 3600;

export async function GET() {
  const now = new Date();
  const site = siteUrl();
  const where = site ? site.host : "the ShineEye dashboard";
  const load = await getWeekData(weekDays(now)[0]);
  const s = summarizeWeek(load.ok ? load.data : { hunterDays: [], detections: [], confirmedAt: [] }, now);
  const row = (label: string, value: string, note?: string) => (
    <div style={{ display: "flex", flexDirection: "column", marginTop: 44 }}>
      <div style={{ display: "flex", fontSize: 92, fontWeight: 800, color: "#06402d", lineHeight: 1 }}>{value}</div>
      <div style={{ display: "flex", fontSize: 36, marginTop: 10 }}>{label}</div>
      {note ? <div style={{ display: "flex", fontSize: 28, color: "#4a5a51", marginTop: 6 }}>{note}</div> : null}
    </div>
  );
  return new ImageResponse(
    (
      <div style={{ width: "100%", height: "100%", display: "flex", flexDirection: "column", background: "#eaf2ec",
                    padding: "80px 84px", color: "#13231b" }}>
        <div style={{ display: "flex", fontSize: 44, fontWeight: 700, color: "#06402d" }}>ShineEye this week</div>
        <div style={{ display: "flex", fontSize: 32, color: "#4a5a51", marginTop: 8 }}>
          {formatDate(s.from)} to {formatDate(s.to)}
        </div>
        {s.hasData ? (
          <div style={{ display: "flex", flexDirection: "column" }}>
            {row("new website addresses checked", s.checked, s.checkedDays === "7 of 7 days" ? undefined : `Counted on ${s.checkedDays}`)}
            {row("flagged as possible fake INEC sites", s.flagged)}
            {row("confirmed fake by two reviewers", s.confirmed)}
          </div>
        ) : (
          <div style={{ display: "flex", fontSize: 48, marginTop: 120 }}>No data yet this week.</div>
        )}
        <div style={{ display: "flex", fontSize: 38, fontWeight: 700, marginTop: "auto", padding: "28px 32px",
                      background: "#ffffff", border: "3px solid #0b6e4f", borderRadius: 12 }}>
          {TIP}
        </div>
        <div style={{ display: "flex", fontSize: 26, color: "#4a5a51", marginTop: 28 }}>
          Check a link: {where}. Not affiliated with INEC.
        </div>
      </div>
    ),
    { width: 1080, height: 1350 },
  );
}
