import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync, existsSync } from "node:fs";
import { mulberry32, shuffled } from "../../site/js/core/rng.js";
import { assembleTest, seenCounts } from "../../site/js/core/assemble.js";
import { scoreBySection, overall, level, sectionHistory, aggregate } from "../../site/js/core/stats.js";
import { buildExport, encodeCode, decodeCode, buildMailto, wrapCode, exportFilename, CODE_BEGIN } from "../../site/js/core/export.js";
import { createStorage } from "../../site/js/core/storage.js";
import { createAccounts, cohortOptions, emailProblem, sidFor, AccountError } from "../../site/js/core/accounts.js";
import { historyMonths, cutoffDate, retentionLabel, restoreRequestMailto } from "../../site/js/core/retention.js";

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
  assert.deepEqual(Object.keys(e.answers[0]), ["q", "h", "s", "c", "ok", "f", "t", "o"]);
  assert.equal(e.answers[0].o, "A", "option order travels with the answer");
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
  const many = Array.from({ length: 33 }, (_, i) => ({ q: `rpt-0${10 + i}`, h: (i * 2654435761 >>> 0).toString(16).padStart(8, "0"), s: "reporting", c: "ABCD"[i % 4], ok: i % 3 ? 1 : 0, f: "klg"[i % 3], t: 20 + i * 7, order: ["ABCD", "DCBA", "BDAC", "CADB"][i % 4].split("") }));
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

const memBackend = () => {
  const m = new Map();
  return { getItem: (k) => (m.has(k) ? m.get(k) : null), setItem: (k, v) => m.set(k, v), removeItem: (k) => m.delete(k) };
};

test("storage: each student gets their own namespace on a shared browser", () => {
  const shared = memBackend();
  const ann = createStorage(shared, "aaaa");
  const ben = createStorage(shared, "bbbb");
  ann.saveAttempt({ id: "x", submittedAt: "1", answers: [], sentAt: null });
  assert.equal(ann.getAttempts().length, 1);
  assert.equal(ben.getAttempts().length, 0, "Ben cannot see Ann's tests");
  ann.saveProgress({ test: {}, answers: [] });
  assert.equal(ben.getProgress(), null);
});

test("storage: a history file only restores for the student it belongs to", () => {
  const mine = createStorage(memBackend(), "aaaa");
  mine.saveProfile({ name: "Ann", email: "ann@utah.edu", cohort: "Fall 2026", sid: "aaaa" });
  const file = { kind: "ucrew-history", version: 1, profile: { name: "Ben", email: "ben@utah.edu" }, attempts: [{ id: "z", answers: [] }] };
  assert.throws(() => mine.restore(file), /different student/);
  file.profile.email = "ANN@utah.edu";
  assert.equal(mine.restore(file), 1, "email match is case-insensitive");
});

// Accounts are created and checked in the browser; nothing about them is shared.
const memBackend2 = () => { const m = new Map(); return { getItem: (k) => (m.has(k) ? m.get(k) : null), setItem: (k, v) => m.set(k, String(v)), removeItem: (k) => m.delete(k), _m: m }; };
const fast = { iterations: 1000 };

test("accounts: create, sign in, and reject the wrong password", async () => {
  const be = memBackend2();
  const acc = createAccounts(be, fast);
  const ann = await acc.create({ name: "  Ann   Lee ", email: " Ann.Lee@Utah.edu ", cohort: "Fall 2026", password: " correct-horse ", confirm: "correct-horse" });
  assert.deepEqual({ ...ann, sid: "x" }, { sid: "x", name: "Ann Lee", email: "ann.lee@utah.edu", cohort: "Fall 2026" });
  assert.match(ann.sid, /^u[0-9a-f]{16}$/);
  assert.equal(ann.sid, await sidFor("ANN.LEE@utah.edu"), "the id depends only on the email");
  const ok = await acc.signIn("ANN.lee@utah.edu ", "correct-horse");
  assert.equal(ok.ok, true);
  assert.equal(ok.profile.sid, ann.sid);
  assert.deepEqual(await acc.signIn("ann.lee@utah.edu", "wrong-horse"), { ok: false, reason: "password" });
  assert.deepEqual(await acc.signIn("ann.lee@utah.edu", ""), { ok: false, reason: "password" });
  assert.deepEqual(await acc.signIn("nobody@utah.edu", "correct-horse"), { ok: false, reason: "none" });
  assert.deepEqual(await acc.signIn("", ""), { ok: false, reason: "email" });
  const stored = be.getItem("ucrew.accounts.v1");
  assert.equal(stored.includes("correct-horse"), false, "the password itself is never stored");
  // a fresh instance over the same storage (a page reload) still knows the account
  assert.equal((await createAccounts(be, fast).signIn("ann.lee@utah.edu", "correct-horse")).ok, true);
});

test("accounts: validation messages and duplicates", async () => {
  const acc = createAccounts(memBackend2(), fast);
  const good = { name: "Bo Kim", email: "bo@utah.edu", cohort: "Spring 2027", password: "abcdef", confirm: "abcdef" };
  const fails = async (patch, code) => {
    await assert.rejects(() => acc.create({ ...good, ...patch }), (e) => e instanceof AccountError && e.code === code, code);
  };
  await fails({ name: " " }, "name");
  await fails({ email: "bo@gmail.com" }, "email");
  await fails({ email: "bo@utah.edu.evil.com" }, "email");
  await fails({ cohort: "" }, "cohort");
  await fails({ password: "abcde", confirm: "abcde" }, "password");
  await fails({ confirm: "abcdeg" }, "confirm");
  assert.equal((await acc.create(good)).email, "bo@utah.edu");
  await fails({ email: "BO@utah.edu", name: "Someone Else" }, "exists");
  assert.equal(emailProblem("a.b+demo@utah.edu"), null, "plus addresses are fine");
  assert.equal(emailProblem("a@mail.utah.edu"), null, "utah.edu subdomains are fine");
  assert.match(emailProblem("a@utah.com"), /@utah\.edu/);
});

test("accounts: reset removes the account so it can be created again", async () => {
  const be = memBackend2();
  const acc = createAccounts(be, fast);
  const base = { name: "Cy Dee", email: "cy@utah.edu", cohort: "Fall 2026", password: "first-pass", confirm: "first-pass" };
  const first = await acc.create(base);
  const hist = createStorage(be, first.sid);
  hist.saveProfile(first);
  hist.saveAttempt({ id: "t1", submittedAt: "2026-10-01T10:00:00Z", answers: [] });
  assert.equal((await acc.find("CY@utah.edu")).name, "Cy Dee");
  hist.wipe();
  assert.equal(await acc.remove("cy@utah.edu"), true);
  assert.equal(await acc.remove("cy@utah.edu"), false);
  assert.equal(await acc.find("cy@utah.edu"), null);
  assert.deepEqual(hist.getAttempts(), []);
  assert.equal(hist.getProfile(), null);
  const again = await acc.create({ ...base, password: "second-pass", confirm: "second-pass" });
  assert.equal(again.sid, first.sid, "same email, same history namespace, so a restore file still fits");
  assert.equal((await acc.signIn("cy@utah.edu", "first-pass")).ok, false);
  assert.equal((await acc.signIn("cy@utah.edu", "second-pass")).ok, true);
});

test("accounts: two students on one browser stay separate", async () => {
  const be = memBackend2();
  const acc = createAccounts(be, fast);
  const a = await acc.create({ name: "Ann Lee", email: "ann@utah.edu", cohort: "Fall 2026", password: "aaaaaa" });
  const b = await acc.create({ name: "Ben Ode", email: "ben@utah.edu", cohort: "Fall 2026", password: "bbbbbb" });
  assert.notEqual(a.sid, b.sid);
  assert.equal((await acc.signIn("ann@utah.edu", "bbbbbb")).ok, false);
});

test("accounts: semester choices are generated from the date, or from the config", () => {
  const opts = cohortOptions({}, new Date("2026-12-07T12:00:00Z"));
  const values = opts.map((o) => o.value);
  assert.equal(values[0], "Spring 2027", "newest first, starting with the next semester");
  assert.equal(values[1], "Fall 2026");
  assert.equal(values[2], "Summer 2026");
  assert.equal(values[9], "Spring 2024");
  assert.equal(values.length, 13, "twelve semesters plus the practice option");
  assert.equal(values.at(-1), "Demo", "practice option last");
  assert.match(opts.at(-1).label, /not counted/);
  assert.equal(new Set(values).size, values.length);
  assert.deepEqual(cohortOptions({ cohorts: ["Fall 2025", "Spring 2026"] }).map((o) => o.value), ["Fall 2025", "Spring 2026", "Demo"]);
  assert.equal(cohortOptions({}, new Date("2027-03-01T12:00:00Z"))[0].value, "Summer 2027");
  assert.equal(cohortOptions({}, new Date("2027-09-01T12:00:00Z"))[0].value, "Spring 2028");
});

test("retention: cutoff, label and the restore-request email", () => {
  assert.equal(historyMonths({}), 24);
  assert.equal(historyMonths({ history_months: 12 }), 12);
  const now = new Date("2026-12-07T12:00:00Z");
  assert.equal(cutoffDate({ history_months: 24 }, now).getUTCFullYear(), 2024);
  assert.equal(retentionLabel({ history_months: 24 }), "two years");
  assert.equal(retentionLabel({ history_months: 18 }), "18 months");
  const url = restoreRequestMailto({ export_email: "boss@utah.edu", recipient_name: "Creed", email_subject_prefix: "UCREW competency results" },
    { name: "Test Student", email: "ts@utah.edu", cohort: "Fall 2026" });
  assert.ok(url.startsWith("mailto:boss@utah.edu?subject="));
  const body = decodeURIComponent(url.split("&body=")[1]);
  assert.match(body, /Hi Creed/);
  assert.match(body, /Email: ts@utah.edu/);
  assert.match(body, /Cohort: Fall 2026/);
  assert.ok(restoreRequestMailto({ export_email: "boss@utah.edu" }, null).startsWith("mailto:boss@utah.edu"), "works without a profile");
});

test("storage: prune drops tests older than the cutoff and restore respects it", () => {
  const mk = () => { const m = new Map(); return { getItem: (k) => (m.has(k) ? m.get(k) : null), setItem: (k, v) => m.set(k, v), removeItem: (k) => m.delete(k) }; };
  const s = createStorage(mk());
  s.saveProfile(profile);
  s.saveAttempt({ id: "old", submittedAt: "2023-01-10T10:00:00Z", answers: [] });
  s.saveAttempt({ id: "new", submittedAt: "2026-09-01T10:00:00Z", answers: [] });
  s.saveAttempt({ id: "odd", submittedAt: "not a date", answers: [] });
  const cutoff = cutoffDate({ history_months: 24 }, new Date("2026-12-07T12:00:00Z"));
  assert.equal(s.prune(cutoff), 1);
  assert.deepEqual(s.getAttempts().map((a) => a.id).sort(), ["new", "odd"]);
  assert.equal(s.prune(cutoff), 0, "second prune removes nothing");

  const backup = { kind: "ucrew-history", version: 1, profile, attempts: [
    { id: "old2", submittedAt: "2022-05-01T10:00:00Z", answers: [] }, { id: "new2", submittedAt: "2026-10-01T10:00:00Z", answers: [] }] };
  const t = createStorage(mk());
  assert.equal(t.restore(backup, cutoff), 1);
  assert.deepEqual(t.getAttempts().map((a) => a.id), ["new2"]);
});
