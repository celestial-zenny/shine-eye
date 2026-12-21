import type { Metadata } from "next";

import { DataNotice } from "@/components/DataNotice";
import { getTrainerResults } from "@/lib/data";
import { AUDIENCES, LESSONS } from "@/lib/learn";
import { canonical } from "@/lib/site";
import { countText } from "@/lib/trends";

export const revalidate = 60;
export const metadata: Metadata = {
  title: "Spot the fake: how people do",
  description:
    "For each made-up message in the ShineEye quiz: how many answers, and the share right. Counts only; under 10 " +
    "answers shows as \u201cfewer than 10\u201d.",
  alternates: canonical("/learn/results"),
};

export default async function LearnResultsPage() {
  const load = await getTrainerResults();
  const byId = new Map((load.ok ? load.data : []).map((r) => [r.lesson_id, r]));
  return (
    <>
      <h1>How people do on each question</h1>
      <p className="explain">
        From the WhatsApp quiz. We keep counts per question, never who answered. A question with fewer than 10 answers
        shows &ldquo;fewer than 10&rdquo;, and the share right is rounded to the nearest 10%.
      </p>
      {!load.ok ? (
        <DataNotice reason={load.reason} />
      ) : (
        AUDIENCES.map((a) => (
          <section key={a.key} aria-labelledby={`aud-${a.key}`}>
            <h2 id={`aud-${a.key}`}>{a.label}</h2>
            <table className="trends">
              <thead>
                <tr><th scope="col">Message (made up)</th><th scope="col">Answer</th><th scope="col">Answers</th><th scope="col">Right</th></tr>
              </thead>
              <tbody>
                {LESSONS.filter((l) => l.audience === a.key).map((l) => {
                  const r = byId.get(l.id);
                  const shown = r && typeof r.answered === "number" && r.answered >= 10 && typeof r.percent_right === "number";
                  return (
                    <tr key={l.id}>
                      <th scope="row" className="learn-cell">{l.scenario.en}</th>
                      <td>{l.answer}</td>
                      <td>{countText(shown ? r.answered : null)}</td>
                      <td>{shown ? `${r.percent_right}%` : "\u2013"}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </section>
        ))
      )}
    </>
  );
}
