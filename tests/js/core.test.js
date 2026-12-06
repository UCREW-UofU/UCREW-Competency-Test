import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync, existsSync } from "node:fs";
import { mulberry32, shuffled } from "../../site/js/core/rng.js";
import { assembleTest, seenCounts } from "../../site/js/core/assemble.js";
import { scoreBySection, overall, level, sectionHistory, aggregate } from "../../site/js/core/stats.js";
import { buildExport, encodeCode, decodeCode, buildMailto, wrapCode, exportFilename, CODE_BEGIN } from "../../site/js/core/export.js";
import { createStorage } from "../../site/js/core/storage.js";

const opts = (...ids) => ids.map((id) => ({ id, text: `opt ${id}` }));
const q = (id, s, extra = {}) => ({ id, h: "h" + id, s, stem: id, options: opts("A", "B", "C", "D"), answer: "B", status: "active", ...extra });
const bank = {
  version: "v1",
  sections: [
    { id: "s1", title: "One", part: 1, draw: 2, count: 4 },
    { id: "s2", title: "Two", part: 1, draw: 3, count: 2 },
    { id: "s3", title: "Empty", part: 2, draw: 2, count: 0 },
  ],
  questions: [q("a1", "s1"), q("a2", "s1"), q("a3", "s1"), q("a4", "s1"), q("b1", "s2"), q("b2", "s2"), q("r1", "s1", { status: "retired" })],
};

test("rng is deterministic and shuffle is a permutation", () => {
  const a = shuffled([1, 2, 3, 4, 5, 6], mulberry32(7));
  const b = shuffled([1, 2, 3, 4, 5, 6], mulberry32(7));
  assert.deepEqual(a, b);
  assert.deepEqual([...a].sort(), [1, 2, 3, 4, 5, 6]);
});

test("assemble draws per section, skips retired and empty sections, no duplicates", () => {
  const t = assembleTest(bank, [], { seed: 1 });
  const by = (s) => t.items.filter((i) => i.s === s).map((i) => i.qid);
  assert.equal(by("s1").length, 2);
  assert.equal(by("s2").length, 2, "draw is capped at the pool size");
  assert.equal(by("s3").length, 0);
  assert.ok(!t.items.some((i) => i.qid === "r1"));
  assert.equal(new Set(t.items.map((i) => i.qid)).size, t.items.length);
  assert.deepEqual(t.items.map((i) => i.s), ["s1", "s1", "s2", "s2"], "grouped by section in bank order");
  for (const it of t.items) assert.deepEqual([...it.order].sort(), ["A", "B", "C", "D"]);
});

test("same seed gives the same test; different seeds differ", () => {
  const a = assembleTest(bank, [], { seed: 5 });
  const b = assembleTest(bank, [], { seed: 5 });
  assert.deepEqual(a.items, b.items);
  const variants = new Set();
  for (let s = 0; s < 30; s++) variants.add(JSON.stringify(assembleTest(bank, [], { seed: s }).items));
  assert.ok(variants.size > 10);
});

test("assemble prefers questions the student has not seen", () => {
  const past = [{ answers: [{ q: "a1" }, { q: "a2" }] }];
  for (let seed = 0; seed < 25; seed++) {
    const ids = assembleTest(bank, past, { seed }).items.filter((i) => i.s === "s1").map((i) => i.qid);
    assert.deepEqual([...ids].sort(), ["a3", "a4"]);
  }
  assert.deepEqual(seenCounts(past), { a1: 1, a2: 1 });
});

test("shuffle:false keeps original option order", () => {
  const b2 = { ...bank, questions: [q("x1", "s1", { shuffle: false })], sections: [bank.sections[0]] };
  for (let seed = 0; seed < 10; seed++) assert.deepEqual(assembleTest(b2, [], { seed }).items[0].order, ["A", "B", "C", "D"]);
});

test("option order is actually shuffled across seeds", () => {
  const orders = new Set();
  for (let seed = 0; seed < 40; seed++) orders.add(assembleTest(bank, [], { seed }).items[0].order.join(""));
  assert.ok(orders.size > 8);
});

const answers = [
  { q: "a1", h: "ha1", s: "s1", c: "B", ok: true, f: "k", t: 10 },
  { q: "a2", h: "ha2", s: "s1", c: "A", ok: false, f: "g", t: 20 },
  { q: "b1", h: "hb1", s: "s2", c: "B", ok: true, f: "l", t: 30 },
];

test("stats: per-section scores, overall and levels", () => {
  assert.deepEqual(scoreBySection(answers), { s1: { n: 2, correct: 1 }, s2: { n: 1, correct: 1 } });
  assert.deepEqual(overall(answers), { n: 3, correct: 2, pct: 67 });
  const th = { strong: 85, developing: 60 };
  assert.equal(level(90, th), "strong");
  assert.equal(level(60, th), "developing");
  assert.equal(level(59, th), "focus");
});

test("stats: history is chronological and aggregates add up", () => {
  const attempts = [
    { id: "2", submittedAt: "2027-01-02", answers: [{ s: "s1", ok: true }, { s: "s1", ok: true }] },
    { id: "1", submittedAt: "2026-01-01", answers: [{ s: "s1", ok: false }, { s: "s1", ok: true }] },
  ];
  assert.deepEqual(sectionHistory(attempts, "s1").map((p) => p.pct), [50, 100]);
  assert.deepEqual(aggregate(attempts), { s1: { n: 4, correct: 3 } });
});

const profile = { name: "Test Student", email: "Test.Student@Utah.edu ", cohort: "Fall 2026" };
const attempt = { id: "att-1", startedAt: "2026-12-06T16:00:00.000Z", submittedAt: "2026-12-06T16:25:00.000Z", bankVersion: "v1",
  answers: answers.map((a) => ({ ...a, snap: { stem: "SHOULD NOT LEAK" }, order: ["A"] })) };
const config = { export_email: "creed@example.edu", recipient_name: "Creed", email_subject_prefix: "UCREW competency results" };

test("export: normalizes email, drops snapshots, keeps compact answers", () => {
  const e = buildExport(profile, attempt);
  assert.equal(e.email, "test.student@utah.edu");
  assert.equal(e.answers.length, 3);
  assert.equal(JSON.stringify(e).includes("SHOULD NOT LEAK"), false);
  assert.deepEqual(Object.keys(e.answers[0]), ["q", "h", "s", "c", "ok", "f", "t"]);
  assert.equal(e.answers[0].ok, 1);
  assert.match(exportFilename(e), /^ucrew-results_test\.student_20261206-1625\.json$/);
});

test("export: code round-trips", async () => {
  const e = buildExport(profile, attempt);
  const code = await encodeCode(e);
  assert.match(code, /^UCREW1\.[A-Za-z0-9_-]+$/);
  assert.deepEqual(await decodeCode(code), e);
  assert.deepEqual(await decodeCode(wrapCode(code).replace(CODE_BEGIN, "").replace(/-----END.*/, "")), e, "whitespace and line wraps are ignored");
});

test("export: realistic 33-answer test fits in a mailto link with the code included", async () => {
  const many = Array.from({ length: 33 }, (_, i) => ({ q: `rpt-0${10 + i}`, h: (i * 2654435761 >>> 0).toString(16).padStart(8, "0"), s: "reporting", c: "ABCD"[i % 4], ok: i % 3 ? 1 : 0, f: "klg"[i % 3], t: 20 + i * 7 }));
  const e = buildExport(profile, { ...attempt, answers: many });
  const code = await encodeCode(e);
  const mail = buildMailto(config, e, code);
  assert.ok(mail.codeIncluded, `mailto length ${mail.url.length}`);
  assert.ok(mail.url.length <= 1900);
  assert.ok(mail.url.startsWith("mailto:creed@example.edu?subject="));
});

test("export: mailto drops the code (but still works) when it would be too long", () => {
  const e = buildExport(profile, attempt);
  const mail = buildMailto(config, e, "UCREW1." + "A".repeat(4000));
  assert.equal(mail.codeIncluded, false);
  assert.ok(mail.url.length < 1900);
});

test("storage: attempts, updates, backup and restore", () => {
  const mem = new Map();
  const backend = { getItem: (k) => (mem.has(k) ? mem.get(k) : null), setItem: (k, v) => mem.set(k, v), removeItem: (k) => mem.delete(k) };
  const s = createStorage(backend);
  assert.equal(s.getProfile(), null);
  s.saveProfile(profile);
  s.saveAttempt({ id: "a", submittedAt: "1", answers: [], sentAt: null });
  s.saveAttempt({ id: "b", submittedAt: "2", answers: [], sentAt: null });
  s.updateAttempt("a", { sentAt: "now" });
  assert.equal(s.getAttempt("a").sentAt, "now");
  const backup = s.backup();
  const fresh = createStorage({ getItem: () => null, setItem() {}, removeItem() {} });
  assert.equal(fresh.getAttempts().length, 0);
  const mem2 = new Map();
  const s2 = createStorage({ getItem: (k) => (mem2.has(k) ? mem2.get(k) : null), setItem: (k, v) => mem2.set(k, v), removeItem: (k) => mem2.delete(k) });
  assert.equal(s2.restore(backup), 2);
  assert.equal(s2.restore(backup), 0, "restoring twice does not duplicate");
  assert.equal(s2.getProfile().name, "Test Student");
  assert.throws(() => s2.restore({ nope: 1 }));
});

test("storage: falls back to memory when localStorage is blocked", () => {
  const s = createStorage({ getItem() { throw new Error("blocked"); }, setItem() { throw new Error("blocked"); }, removeItem() {} });
  assert.equal(s.getProfile(), null);
  assert.equal(s.saveProfile(profile), false);
});

const builtBank = new URL("../../site/data/bank.json", import.meta.url);
test("built bank.json (if present): every question is well-formed", { skip: !existsSync(builtBank) }, () => {
  const real = JSON.parse(readFileSync(builtBank, "utf8"));
  assert.ok(real.questions.length >= 100);
  const ids = new Set();
  for (const item of real.questions) {
    assert.ok(!ids.has(item.id), `duplicate ${item.id}`);
    ids.add(item.id);
    assert.ok(item.options.some((o) => o.id === item.answer), `${item.id}: answer not in options`);
    assert.match(item.h, /^[0-9a-f]{8}$/);
  }
  const t = assembleTest(real, []);
  assert.ok(t.items.length >= 25 && t.items.length <= 45);
});
