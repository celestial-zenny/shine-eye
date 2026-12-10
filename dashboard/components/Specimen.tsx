import type { Domain as DomainRow } from "@/lib/data";
import { type Comparison, compareToOfficial, formatDateTime, type Segment, type Swap } from "@/lib/format";
import { ScoreMeter, StatusBadge } from "./StatusBadge";

/**
 * The overview's centrepiece: one suspect address, set large and defanged, with the characters that
 * differ from the genuine INEC address marked, and the genuine address set underneath to compare.
 */
export function Specimen({ domain, official }: { domain: DomainRow; official: string[] }) {
  const comparison = compareToOfficial(domain.domain, official);
  return (
    <figure className="specimen" aria-labelledby="specimen-caption">
      <p className="specimen-when">
        Newest flagged address, first seen {formatDateTime(domain.first_seen)}
      </p>
      {/* --chars: the address as displayed, with each dot shown as [.] */}
      <div className="specimen-addresses"
        style={{ "--chars": domain.domain.length + 2 * (domain.domain.split(".").length - 1) } as React.CSSProperties}>
      <p className="specimen-fake" translate="no">
        <Segments segments={comparison.segments} />
      </p>
      {comparison.kind !== "none" && (
        <p className="specimen-real" translate="no">
          <span className="specimen-real-domain">{comparison.genuine}</span>
          <span className="specimen-real-label">The real INEC address, for comparison</span>
        </p>
      )}
      </div>
      <figcaption id="specimen-caption" className="specimen-caption">
        <Explanation comparison={comparison} />
      </figcaption>
      {domain.reasons.length > 0 && (
        <ul className="specimen-reasons" aria-label="Why ShineEye flagged it">
          {domain.reasons.slice(0, 3).map((r) => <li key={r}>{r}</li>)}
        </ul>
      )}
      <div className="specimen-verdict">
        <StatusBadge status={domain.status} />
        <ScoreMeter label="Domain score" value={domain.domain_score} />
        {domain.risk_score !== null && <ScoreMeter label="Page risk" value={domain.risk_score} />}
      </div>
    </figure>
  );
}

/** Defanged text: every dot is shown as [.] (brackets hidden from screen readers). */
function Defanged({ text }: { text: string }) {
  const parts = text.split(".");
  return (
    <>
      {parts.map((part, i) => (
        <span key={i}>
          {i > 0 && (<><span aria-hidden="true" className="defang">[</span>.<span aria-hidden="true" className="defang">]</span></>)}
          {part}
        </span>
      ))}
    </>
  );
}

function Segments({ segments }: { segments: Segment[] }) {
  return (
    <>
      {segments.map((s, i) =>
        s.mark === "same" ? (
          <Defanged key={i} text={s.text} />
        ) : (
          <mark key={i} className={`examined examined-${s.mark}`}><Defanged text={s.text} /></mark>
        ),
      )}
    </>
  );
}

function describeSwap({ fake, real }: Swap): string {
  if (!real) return `an extra “${fake}”`;
  if (!fake) return `“${real}” left out`;
  return `“${fake}” instead of “${real}”`;
}

function Explanation({ comparison }: { comparison: Comparison }) {
  if (comparison.kind === "lookalike") {
    const n = comparison.swaps.length;
    return (
      <>
        This address is {n === 1 ? "one character" : `${n} characters`} away from {comparison.genuine}:{" "}
        {comparison.swaps.map(describeSwap).join(", ")}.
      </>
    );
  }
  if (comparison.kind === "borrowed") {
    return (
      <>
        This address borrows the name “{comparison.name}” from {comparison.genuine}, but it is not one of INEC's official websites.
      </>
    );
  }
  return <>This address does not copy an INEC address. It was flagged for the reasons below.</>;
}
