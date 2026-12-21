"use client";

import { useEffect, useState } from "react";

import { AUDIENCES, LESSONS, type Lang, type Lesson, loadBest, pickRound, ROUND, saveBest, text } from "@/lib/learn";

const UI = {
  en: {
    who: "Who are you practising for?", start: "Start", real: "Real", fake: "Fake", question: "Question",
    of: "of", right: "Right: this one is", wrong: "Not this time: this one is", habit: "Habit", next: "Next question",
    finish: "See my score", score: "You got", again: "Play again", other: "Choose another group", best: "Your best here",
    ask: "Real or fake?",
  },
  pcm: {
    who: "Na for who you wan practise?", start: "Start", real: "Real", fake: "Fake", question: "Question",
    of: "of", right: "Correct: this one na", wrong: "No be am: this one na", habit: "Habit", next: "Next question",
    finish: "Show my score", score: "You get", again: "Play again", other: "Pick another group", best: "Your best for here",
    ask: "E real or e fake?",
  },
} as const;

type State =
  | { step: "pick" }
  | { step: "play"; audience: string; round: Lesson[]; index: number; score: number; picked: null | "real" | "fake" }
  | { step: "done"; audience: string; score: number };

export function Trainer() {
  const [lang, setLang] = useState<Lang>("en");
  const [state, setState] = useState<State>({ step: "pick" });
  const [best, setBest] = useState<Record<string, number>>({});
  useEffect(() => setBest(loadBest()), []);
  const ui = UI[lang];

  const start = (audience: string) =>
    setState({ step: "play", audience, round: pickRound(LESSONS, audience), index: 0, score: 0, picked: null });

  const languageSwitch = (
    <p className="learn-lang" role="group" aria-label="Language">
      {(["en", "pcm"] as const).map((l) => (
        <button key={l} type="button" aria-pressed={lang === l} onClick={() => setLang(l)}>
          {l === "en" ? "English" : "Pidgin"}
        </button>
      ))}
    </p>
  );

  if (state.step === "pick") {
    return (
      <div className="learn">
        {languageSwitch}
        <h2>{ui.who}</h2>
        <ul className="learn-audiences">
          {AUDIENCES.map((a) => (
            <li key={a.key}>
              <button type="button" className="learn-big" onClick={() => start(a.key)}>
                {a.label}
              </button>
              {a.key in best && <span className="learn-best"> {ui.best}: {best[a.key]}/{ROUND}</span>}
            </li>
          ))}
        </ul>
      </div>
    );
  }

  if (state.step === "done") {
    return (
      <div className="learn" aria-live="polite">
        {languageSwitch}
        <h2>
          {ui.score} {state.score} {ui.of} {ROUND}
        </h2>
        <p className="learn-actions">
          <button type="button" className="learn-big" onClick={() => start(state.audience)}>{ui.again}</button>
          <button type="button" onClick={() => setState({ step: "pick" })}>{ui.other}</button>
        </p>
      </div>
    );
  }

  const lesson = state.round[state.index];
  const last = state.index === state.round.length - 1;
  const answer = (picked: "real" | "fake") => {
    if (state.picked) return;
    setState({ ...state, picked, score: state.score + (picked === lesson.answer ? 1 : 0) });
  };
  const advance = () => {
    if (last) {
      setBest(saveBest(state.audience, state.score));
      setState({ step: "done", audience: state.audience, score: state.score });
    } else {
      setState({ ...state, index: state.index + 1, picked: null });
    }
  };

  return (
    <div className="learn">
      {languageSwitch}
      <p className="learn-progress">
        {ui.question} {state.index + 1} {ui.of} {state.round.length}
      </p>
      <blockquote className="learn-scenario" translate="no">{text(lesson.scenario, lang)}</blockquote>
      <p className="learn-ask">{ui.ask}</p>
      <p className="learn-actions">
        <button type="button" className="learn-big" disabled={!!state.picked} onClick={() => answer("real")}>
          {ui.real}
        </button>
        <button type="button" className="learn-big" disabled={!!state.picked} onClick={() => answer("fake")}>
          {ui.fake}
        </button>
      </p>
      {state.picked && (
        <div className="learn-feedback" aria-live="polite">
          <p className={state.picked === lesson.answer ? "learn-right" : "learn-wrong"}>
            {state.picked === lesson.answer ? "✅" : "❌"} {state.picked === lesson.answer ? ui.right : ui.wrong}{" "}
            <strong>{lesson.answer === "real" ? ui.real.toLowerCase() : ui.fake.toLowerCase()}</strong>.
          </p>
          <ul>
            {lesson.clues.map((c, i) => <li key={i}>{text(c, lang)}</li>)}
          </ul>
          <p>💡 <strong>{ui.habit}:</strong> {text(lesson.habit, lang)}</p>
          <button type="button" className="learn-big" onClick={advance} autoFocus>
            {last ? ui.finish : ui.next}
          </button>
        </div>
      )}
    </div>
  );
}
