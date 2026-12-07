// Reads a history file made by analytics/export_history.py and restores it with the real storage module.
import { readFileSync } from "node:fs";
import { createStorage } from "../../site/js/core/storage.js";
import { overall, aggregate } from "../../site/js/core/stats.js";
import { assembleTest, seenCounts } from "../../site/js/core/assemble.js";

const doc = JSON.parse(readFileSync(process.argv[2], "utf8"));
const bank = JSON.parse(readFileSync(new URL("../../site/data/bank.json", import.meta.url), "utf8"));
const mem = new Map();
const s = createStorage({ getItem: (k) => mem.get(k) ?? null, setItem: (k, v) => mem.set(k, v), removeItem: (k) => mem.delete(k) }, "x");
s.saveProfile({ ...doc.profile, sid: "x" });
const added = s.restore(doc);
const attempts = s.getAttempts();
const seen = seenCounts(attempts);
const next = assembleTest(bank, attempts, { seed: 3 });
const repeats = next.items.filter((it) => seen[it.qid]).length;
process.stdout.write(JSON.stringify({
  added, again: s.restore(doc), tests: attempts.length,
  scores: attempts.map((a) => overall(a.answers).correct),
  allSent: attempts.every((a) => !!a.sentAt),
  withSnap: attempts.flatMap((a) => a.answers).filter((a) => a.snap && a.snap.options.length > 0).length,
  answers: attempts.flatMap((a) => a.answers).length,
  sections: Object.keys(aggregate(attempts)).length,
  seenQuestions: Object.keys(seen).length, repeatsInNextTest: repeats,
}));
