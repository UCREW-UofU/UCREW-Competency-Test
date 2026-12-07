// Prints a real export + its code, built with the same modules the website uses.
// Used by tests/py/test_ingest.py to prove the browser format is readable by the ingest script.
import { readFileSync } from "node:fs";
import { assembleTest } from "../../site/js/core/assemble.js";
import { buildExport, encodeCode, wrapCode } from "../../site/js/core/export.js";

const bank = JSON.parse(readFileSync(new URL("../../site/data/bank.json", import.meta.url), "utf8"));
const test = assembleTest(bank, [], { seed: 42 });
const qmap = new Map(bank.questions.map((q) => [q.id, q]));
const answers = test.items.map((it, i) => {
  const qq = qmap.get(it.qid);
  const wrong = qq.options.find((o) => o.id !== qq.answer).id;
  const ok = i % 3 !== 0;
  return { q: it.qid, h: it.h, s: it.s, c: ok ? qq.answer : wrong, ok, f: "klg"[i % 3], t: 15 + i, order: it.order };
});
const attempt = { id: process.argv[2] || "fixture-attempt-1", startedAt: "2026-12-06T16:00:00.000Z",
  submittedAt: "2026-12-06T16:25:00.000Z", bankVersion: bank.version, answers };
const exp = buildExport({ name: "Fixture Student", email: "fixture@utah.edu", cohort: "Fall 2026" }, attempt);
const code = await encodeCode(exp);
process.stdout.write(JSON.stringify({ export: exp, code, wrapped: wrapCode(code) }));
