import type { Counts } from "@/lib/data";
import { plural } from "@/lib/format";

/**
 * Flagged → confirmed → taken down as bars sized against all flagged domains, so the drop at each
 * stage is visible. Each count includes the stages after it (a taken-down site was also confirmed).
 */
export function Funnel({ counts }: { counts: Counts }) {
  const top = Math.max(1, counts.flagged);
  const stages = [
    { key: "flagged", label: "Flagged automatically", value: counts.flagged, note: "score of 40 or more" },
    { key: "confirmed", label: "Confirmed fake", value: counts.confirmed, note: "reviewed by a person" },
    { key: "down", label: "Taken down", value: counts.taken_down, note: "offline after a report" },
  ];
  return (
    <section className="funnel" aria-labelledby="funnel-title">
      <h2 id="funnel-title">From first sighting to takedown</h2>
      <ol className="funnel-stages">
        {stages.map((s) => (
          <li key={s.key} className={`funnel-stage funnel-${s.key}`}>
            <span className="funnel-value">{s.value.toLocaleString("en-GB")}</span>
            <span className="funnel-label">
              {s.label} <span className="funnel-note">({s.note})</span>
            </span>
            <span className="funnel-bar" aria-hidden="true">
              <span style={{ width: `${(s.value / top) * 100}%` }} />
            </span>
          </li>
        ))}
      </ol>
      <p className="funnel-campaigns">
        Scanned sites that share one phishing kit are grouped into campaigns: {plural(counts.campaigns, "campaign")}{" "}
        so far.
      </p>
    </section>
  );
}
