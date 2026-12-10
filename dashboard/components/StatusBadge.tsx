import { STATUS_LABELS, type Status } from "@/lib/format";

/** Flagged from this score up; drawn as a tick on every score bar. */
export const FLAG_THRESHOLD = 40;

export function StatusBadge({ status }: { status: Status }) {
  return <span className={`badge badge-${status}`}>{STATUS_LABELS[status]}</span>;
}

/** A score out of 100, as text plus a bar with a tick where "flagged" starts. The text carries the meaning. */
export function ScoreMeter({ label, value }: { label: string; value: number | null }) {
  if (value === null) return null;
  const pct = Math.max(0, Math.min(100, value));
  return (
    <span className="score">
      <span className="score-text">
        {label} <strong>{value}</strong>/100
      </span>
      <span className="score-bar" aria-hidden="true">
        <span className="score-fill" style={{ width: `${pct}%` }} />
        <span className="score-tick" style={{ left: `${FLAG_THRESHOLD}%` }} />
      </span>
    </span>
  );
}
