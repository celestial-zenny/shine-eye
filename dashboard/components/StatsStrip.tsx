import { type HunterDay, formatDate, formatDateTime, formatTime, summarizeHunter } from "@/lib/format";

/**
 * What the hunter has checked, so a quiet day reads as "watched and nothing found" rather than
 * "nothing running". Shows nothing until the hunter has reported at least once.
 */
export function StatsStrip({ days, now }: { days: HunterDay[]; now: Date }) {
  const s = summarizeHunter(days, now);
  if (!s) return null;
  const when = s.isToday ? "today" : `on ${formatDate(`${s.latest.day}T12:00:00Z`)}`;
  return (
    <section className="stats" aria-labelledby="stats-title">
      <h2 id="stats-title" className="visually-hidden">What ShineEye has checked</h2>
      <dl className="stats-list">
        <div className="stats-item">
          <dt>New addresses checked {when}</dt>
          <dd>{s.latest.checked.toLocaleString("en-GB")}</dd>
        </div>
        <div className="stats-item">
          <dt>Highest score {when}</dt>
          <dd>
            {s.latest.top_score}
            <span className="stats-unit"> out of 100</span>
          </dd>
          <dd className="stats-note">Flagged at 40</dd>
        </div>
        <div className="stats-item">
          <dt>Checked in the last 7 days</dt>
          <dd>{s.weekChecked.toLocaleString("en-GB")}</dd>
        </div>
        <div className={`stats-item${s.stale ? " stats-stale" : ""}`}>
          <dt>Certificate feed</dt>
          {s.stale ? (
            <>
              <dd>Silent</dd>
              <dd className="stats-note">No report since {formatDateTime(s.lastSeen)}. New fakes may show up late.</dd>
            </>
          ) : (
            <>
              <dd>Live</dd>
              <dd className="stats-note">Last address read at {formatTime(s.lastSeen)}</dd>
            </>
          )}
        </div>
      </dl>
      <p className="stats-explain">
        Each new HTTPS certificate is scored for how closely its address copies INEC&apos;s. Only addresses that score
        40 or more are kept and shown; the rest are counted here and dropped. An address renewed several
        times in a row is counted once.
      </p>
    </section>
  );
}
