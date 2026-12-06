import { mulberry32, shuffled, randomSeed, newId } from "./rng.js";

/** How many times each question id appears in a student's past attempts. */
export function seenCounts(attempts) {
  const seen = {};
  for (const attempt of attempts) {
    for (const a of attempt.answers) seen[a.q] = (seen[a.q] || 0) + 1;
  }
  return seen;
}

/**
 * Draw a test: for every section pick `draw` random active questions,
 * preferring ones this student has seen least. Questions stay grouped by
 * section (in bank order); order within a section and option order are shuffled.
 */
export function assembleTest(bank, pastAttempts = [], { seed } = {}) {
  const useSeed = seed ?? randomSeed();
  const rng = mulberry32(useSeed);
  const seen = seenCounts(pastAttempts);
  const items = [];

  for (const section of bank.sections) {
    const pool = bank.questions.filter((q) => q.s === section.id && q.status === "active");
    if (!pool.length) continue;
    // integer = times seen, fraction = random tie-break => least seen first, random among equals
    const ranked = pool
      .map((q) => ({ q, key: (seen[q.id] || 0) + rng() * 0.999 }))
      .sort((a, b) => a.key - b.key)
      .slice(0, Math.min(section.draw, pool.length))
      .map((x) => x.q);
    for (const q of shuffled(ranked, rng)) {
      const ids = q.options.map((o) => o.id);
      items.push({
        qid: q.id,
        h: q.h,
        s: q.s,
        order: q.shuffle === false ? ids : shuffled(ids, rng),
      });
    }
  }

  return {
    id: newId(),
    seed: useSeed,
    bankVersion: bank.version,
    startedAt: new Date().toISOString(),
    items,
  };
}
