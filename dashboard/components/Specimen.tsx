import type { Domain as DomainRow } from "@/lib/data";
import { type Comparison, compareToOfficial, formatDateTime, type Pair, type Segment, type Swap } from "@/lib/format";
import { ScoreMeter, StatusBadge } from "./StatusBadge";

/**
 * The overview's centrepiece: the newest suspect address, one letter per box under the genuine INEC
 * address, with the letters that differ marked.
 */
export function Specimen({ domain, official, example = false }: {
  domain: Pick<DomainRow, "domain" | "first_seen"> & Partial<DomainRow>;
  official: string[];
  example?: boolean;
}) {
  const comparison = compareToOfficial(domain.domain, official);
  return (
    <figure className="specimen" aria-labelledby="specimen-caption">
      <p className="specimen-when">
        {example
          ? <><strong>Made-up example.</strong> No fake has been confirmed by a reviewer yet, so this address is invented.</>
          : <>Newest confirmed fake, first seen {formatDateTime(domain.first_seen)}</>}
      </p>
      {/* Screen readers get the addresses as text; the letter boxes below are a picture of the same thing. */}
      <p className="visually-hidden">
        {example ? "Made-up example address" : "Confirmed fake address"}: <Defanged text={domain.domain} />.
        {comparison.kind !== "none" && <> Real INEC address: {comparison.genuine}.</>}
      </p>
      {comparison.kind === "lookalike" ? (
        <PairedComb pairs={comparison.pairs} />
      ) : (
        <>
          <SingleComb segments={comparison.segments} />
          {comparison.kind === "borrowed" && (
            <p className="specimen-genuine" aria-hidden="true">
              <span className="specimen-genuine-label">Real INEC address</span>{" "}
              <span className="specimen-genuine-domain" translate="no">{comparison.genuine}</span>
            </p>
          )}
        </>
      )}
      <figcaption id="specimen-caption" className="specimen-caption">
        <Explanation comparison={comparison} />
      </figcaption>
      {!example && domain.reasons && domain.reasons.length > 0 && (
        <ul className="specimen-reasons" aria-label="Why ShineEye flagged it">
          {domain.reasons.slice(0, 3).map((r) => <li key={r}>{r}</li>)}
        </ul>
      )}
      {!example && domain.status && (
        <div className="specimen-verdict">
          <StatusBadge status={domain.status} />
          {domain.domain_score !== undefined && <ScoreMeter label="Domain score" value={domain.domain_score} />}
          {domain.risk_score != null && <ScoreMeter label="Page risk" value={domain.risk_score} />}
        </div>
      )}
    </figure>
  );
}

/**
 * The real address over the flagged one, one letter per box, like the boxes on an INEC registration form.
 * Each column keeps its two letters together when the row wraps. It can't be selected or clicked, so the
 * flagged address can't be copied or opened from here (the defang rule).
 */
function PairedComb({ pairs }: { pairs: Pair[] }) {
  return (
    <div className="comb comb-paired" aria-hidden="true" translate="no" style={{ "--cells": pairs.length } as React.CSSProperties}>
      <p className="comb-key">
        <span className="comb-key-real">Real INEC address, top row</span>
        <span className="comb-key-fake">Flagged address, bottom row</span>
      </p>
      <ol className="comb-cells">
        {pairs.map((p, i) => (
          <li key={i} className={`comb-col comb-${p.mark}`}>
            <span className="cell cell-real">{p.real}</span>
            <span className="cell cell-fake">{p.fake}</span>
          </li>
        ))}
      </ol>
    </div>
  );
}

/** The flagged address alone, one letter per box, with a borrowed INEC name marked. */
function SingleComb({ segments }: { segments: Segment[] }) {
  const cells = segments.flatMap((s) => [...s.text].map((ch) => ({ ch, mark: s.mark })));
  return (
    <div className="comb" aria-hidden="true" translate="no" style={{ "--cells": cells.length } as React.CSSProperties}>
      <ol className="comb-cells">
        {cells.map((c, i) => (
          <li key={i} className={`comb-col comb-${c.mark}`}>
            <span className="cell cell-fake">{c.ch}</span>
          </li>
        ))}
      </ol>
    </div>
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
