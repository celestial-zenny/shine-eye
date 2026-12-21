"use client";

import { useState } from "react";

import { check, type CheckResult, MAX_ADDRESSES } from "@/lib/check";

const ICON = { official: "✅", danger: "🛑", caution: "⚠️", none: "ℹ️" } as const;

/** Scores what is typed in this browser only. The form never submits: there is nowhere to submit to. */
export function LinkChecker() {
  const [text, setText] = useState("");
  const [results, setResults] = useState<CheckResult[] | null>(null);
  return (
    <div className="checker">
      <form
        onSubmit={(event) => {
          event.preventDefault();
          setResults(check(text));
        }}
      >
        <label htmlFor="check-input">Paste a link, a web address or a whole message (up to {MAX_ADDRESSES} addresses)</label>
        <textarea
          id="check-input"
          rows={3}
          value={text}
          onChange={(event) => setText(event.target.value)}
          autoComplete="off"
          autoCorrect="off"
          spellCheck={false}
          maxLength={4000}
        />
        <button type="submit" className="learn-big">Check</button>
      </form>
      <div aria-live="polite">
        {results !== null && results.length === 0 && (
          <p>I could not find a web address in that. Paste the link itself, for example inec-portal.example.</p>
        )}
        {results?.map((r) => (
          <section key={r.host} className={`check-result check-${r.level}`}>
            <h2>
              <span aria-hidden="true">{ICON[r.level]}</span> {r.title}
            </h2>
            <p className="hash" translate="no">{r.host.replaceAll(".", "\u200b.")}</p>
            {r.reasons.length > 0 && (
              <ul>
                {r.reasons.map((reason) => <li key={reason}>{reason}</li>)}
              </ul>
            )}
            <p>💡 {r.advice}</p>
          </section>
        ))}
      </div>
    </div>
  );
}
