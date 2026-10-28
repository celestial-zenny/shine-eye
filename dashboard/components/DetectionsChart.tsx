import { type DayCount, shortDay } from "@/lib/format";

const WIDTH = 300; // SVG units; the plot stretches to the container, labels are HTML so they keep their size
const HEIGHT = 100;
const GAP = 0.3; // between bars, as a fraction of one day's slot

/** Bars of newly flagged domains per day. Server-rendered SVG: no chart library, no JavaScript. */
export function DetectionsChart({ days }: { days: DayCount[] }) {
  const total = days.reduce((sum, d) => sum + d.detections, 0);
  const max = Math.max(0, ...days.map((d) => d.detections));
  const peaks = days.filter((d) => d.detections === max);
  const scale = Math.max(1, max);
  const slot = WIDTH / days.length;
  const summary =
    total === 0
      ? `No new flagged domains in the last ${days.length} days.`
      : `${total} newly flagged ${total === 1 ? "domain" : "domains"} in the last ${days.length} days. ` +
        (peaks.length === 1
          ? `The busiest day was ${shortDay(peaks[0].day)} with ${max}.`
          : `At most ${max} on any one day.`);

  return (
    <figure className="chart">
      <figcaption>
        <h2 id="chart-title">New flagged domains per day</h2>
        <p id="chart-desc">{summary}</p>
      </figcaption>
      <div className="chart-plot">
        <span className="chart-label chart-max" aria-hidden="true">{scale}</span>
        <svg viewBox={`0 0 ${WIDTH} ${HEIGHT}`} preserveAspectRatio="none" role="img"
          aria-labelledby="chart-title chart-desc" className="chart-svg">
          <line className="chart-grid" x1={0} x2={WIDTH} y1={0.5} y2={0.5} vectorEffect="non-scaling-stroke" />
          {days.map((d, i) => {
            const h = (d.detections / scale) * HEIGHT;
            const x = i * slot + (slot * GAP) / 2;
            return (
              <g key={d.day}>
                <title>{`${shortDay(d.day)}: ${d.detections}`}</title>
                {/* Full-height hit area so the tooltip works on short bars too. */}
                <rect x={i * slot} y={0} width={slot} height={HEIGHT} className="chart-hit" />
                {h > 0 && <rect className="chart-bar" x={x} y={HEIGHT - h} width={slot * (1 - GAP)} height={h} />}
              </g>
            );
          })}
          <line className="chart-axis" x1={0} x2={WIDTH} y1={HEIGHT - 0.5} y2={HEIGHT - 0.5} vectorEffect="non-scaling-stroke" />
        </svg>
        <div className="chart-days" aria-hidden="true">
          <span>{shortDay(days[0].day)}</span>
          <span>{shortDay(days[Math.floor(days.length / 2)].day)}</span>
          <span>{shortDay(days[days.length - 1].day)}</span>
        </div>
      </div>
      <details className="chart-table">
        <summary>Show as a table</summary>
        <table>
          <caption className="visually-hidden">New flagged domains per day</caption>
          <thead>
            <tr><th scope="col">Day</th><th scope="col">New flagged domains</th></tr>
          </thead>
          <tbody>
            {days.map((d) => (
              <tr key={d.day}><td>{shortDay(d.day)}</td><td>{d.detections}</td></tr>
            ))}
          </tbody>
        </table>
      </details>
    </figure>
  );
}
