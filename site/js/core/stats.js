// Pure scoring helpers shared by the results, stats and review screens.

export const LEVELS = {
  strong: "Strong",
  developing: "Developing",
  focus: "Needs focus",
};

export function level(pct, thresholds) {
  if (pct >= thresholds.strong) return "strong";
  if (pct >= thresholds.developing) return "developing";
  return "focus";
}

export function pct(correct, n) {
  return n ? Math.round((correct / n) * 100) : 0;
}

/** {sectionId: {n, correct}} for one attempt's answers. */
export function scoreBySection(answers) {
  const out = {};
  for (const a of answers) {
    const s = (out[a.s] ||= { n: 0, correct: 0 });
    s.n += 1;
    if (a.ok) s.correct += 1;
  }
  return out;
}

export function overall(answers) {
  const correct = answers.filter((a) => a.ok).length;
  return { n: answers.length, correct, pct: pct(correct, answers.length) };
}

export function byDate(attempts) {
  return attempts.slice().sort((a, b) => (a.submittedAt < b.submittedAt ? -1 : 1));
}

/** Chronological accuracy for one section: [{id, date, pct, n}]. */
export function sectionHistory(attempts, sectionId) {
  const series = [];
  for (const attempt of byDate(attempts)) {
    const s = scoreBySection(attempt.answers)[sectionId];
    if (s) series.push({ id: attempt.id, date: attempt.submittedAt, pct: pct(s.correct, s.n), n: s.n });
  }
  return series;
}

/** Lifetime totals per section across all attempts. */
export function aggregate(attempts) {
  const out = {};
  for (const attempt of attempts) {
    for (const [id, s] of Object.entries(scoreBySection(attempt.answers))) {
      const t = (out[id] ||= { n: 0, correct: 0 });
      t.n += s.n;
      t.correct += s.correct;
    }
  }
  return out;
}

export const FLAG_LABEL = { k: "Knew it", l: "Looked it up", g: "Guessed" };
