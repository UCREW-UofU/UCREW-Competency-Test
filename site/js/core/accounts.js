// Accounts live in this browser only. A student creates one with a name, a @utah.edu
// email, the semester they started, and a password. Nothing is sent anywhere.
//
// This is friction, not security. The password is stored as a salted PBKDF2 check value, so
// it can't be read back, but the account list sits in this browser's storage and the
// history next to it is plain text. The aim is to keep students from casually opening
// each other's scores on a shared computer. Creed's workbook is the permanent record.

const enc = new TextEncoder();

export const MIN_PASSWORD = 6;
export const PRACTICE_COHORT = "Demo"; // ingest.py skips this cohort unless asked
const ACCOUNTS_KEY = "ucrew.accounts.v1";
const DEFAULT_ITERATIONS = 150000;
const TERMS = ["Spring", "Summer", "Fall"];

export class AccountError extends Error {
  constructor(code, message) {
    super(message);
    this.code = code;
  }
}

export const normalizeEmail = (e) => String(e || "").trim().toLowerCase();
export const cleanName = (n) => String(n || "").replace(/\s+/g, " ").trim();

/** Null when the address is acceptable, otherwise a message for the student. */
export function emailProblem(email, domain = "utah.edu") {
  const d = String(domain).replace(/^@/, "").toLowerCase().replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const ok = new RegExp(`^[a-z0-9._%+-]+@([a-z0-9-]+\\.)*${d}$`).test(email);
  return ok ? null : `Use your @${String(domain).replace(/^@/, "")} email address.`;
}

/** Semester choices for the sign-up form, newest first, then the practice option. */
export function cohortOptions(config = {}, now = new Date()) {
  let labels;
  if (Array.isArray(config.cohorts) && config.cohorts.length) {
    labels = config.cohorts.map(String);
  } else {
    const month = now.getMonth() + 1;
    let year = now.getFullYear();
    let term = month <= 5 ? 0 : month <= 7 ? 1 : 2;
    term += 1; // start from the next semester, since new hires often sign up just before it begins
    if (term > 2) { term = 0; year += 1; }
    labels = [];
    for (let i = 0; i < 12; i++) {
      labels.push(`${TERMS[term]} ${year}`);
      term -= 1;
      if (term < 0) { term = 2; year -= 1; }
    }
  }
  return [
    ...labels.map((l) => ({ value: l, label: l })),
    { value: PRACTICE_COHORT, label: "Just trying it out (results are not counted)" },
  ];
}

function toB64Url(bytes) {
  let bin = "";
  for (const b of bytes) bin += String.fromCharCode(b);
  return btoa(bin).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

function fromB64Url(text) {
  const b64 = text.replace(/-/g, "+").replace(/_/g, "/");
  const bin = atob(b64 + "=".repeat((4 - (b64.length % 4)) % 4));
  return Uint8Array.from(bin, (c) => c.charCodeAt(0));
}

/** A stable id for a student, derived from their email. It names their history in this browser. */
export async function sidFor(email) {
  const digest = new Uint8Array(await crypto.subtle.digest("SHA-256", enc.encode("ucrew:" + normalizeEmail(email))));
  return "u" + [...digest.slice(0, 8)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

async function passwordCheck(password, salt, iterations) {
  const base = await crypto.subtle.importKey("raw", enc.encode(password), "PBKDF2", false, ["deriveBits"]);
  return new Uint8Array(await crypto.subtle.deriveBits({ name: "PBKDF2", hash: "SHA-256", salt, iterations }, base, 256));
}

function sameBytes(a, b) {
  if (a.length !== b.length) return false;
  let diff = 0;
  for (let i = 0; i < a.length; i++) diff |= a[i] ^ b[i];
  return diff === 0;
}

function memoryBackend() {
  const m = new Map();
  return { getItem: (k) => (m.has(k) ? m.get(k) : null), setItem: (k, v) => void m.set(k, String(v)), removeItem: (k) => void m.delete(k) };
}

function pickBackend(given) {
  if (given) return { store: given, persistent: true };
  for (const kind of ["localStorage", "sessionStorage"]) {
    try {
      const s = globalThis[kind];
      s.setItem("ucrew.probe", "1");
      s.removeItem("ucrew.probe");
      return { store: s, persistent: kind === "localStorage" };
    } catch { /* try the next one */ }
  }
  return { store: memoryBackend(), persistent: false };
}

const publicProfile = (a) => ({ sid: a.sid, name: a.name, email: a.email, cohort: a.cohort });

export function createAccounts(backend, { domain = "utah.edu", iterations = DEFAULT_ITERATIONS } = {}) {
  const { store, persistent } = pickBackend(backend);
  const load = () => {
    try { return JSON.parse(store.getItem(ACCOUNTS_KEY)) || {}; } catch { return {}; }
  };
  const save = (all) => {
    try { store.setItem(ACCOUNTS_KEY, JSON.stringify(all)); } catch {
      throw new AccountError("storage", "This browser won't save accounts (private window?). Try a normal window.");
    }
  };

  return {
    persistent,

    /** {sid, name, email, cohort} for an account on this computer, otherwise null. */
    async find(emailInput) {
      const all = load();
      const a = all[await sidFor(normalizeEmail(emailInput))];
      return a ? publicProfile(a) : null;
    },

    /** Creates the account and returns its profile. Throws AccountError with a message to show. */
    async create({ name, email, cohort, password, confirm }) {
      const nm = cleanName(name);
      const em = normalizeEmail(email);
      const pw = String(password || "").trim();
      if (nm.length < 2) throw new AccountError("name", "Enter your full name.");
      const bad = emailProblem(em, domain);
      if (bad) throw new AccountError("email", bad);
      if (!String(cohort || "").trim()) throw new AccountError("cohort", "Choose the semester you started at U-CREW.");
      if (pw.length < MIN_PASSWORD) throw new AccountError("password", `Use at least ${MIN_PASSWORD} characters for the password.`);
      if (confirm !== undefined && String(confirm).trim() !== pw) throw new AccountError("confirm", "The two passwords don't match.");
      const all = load();
      const sid = await sidFor(em);
      if (all[sid]) throw new AccountError("exists", "An account for that email already exists on this computer. Sign in instead.");
      const salt = crypto.getRandomValues(new Uint8Array(16));
      const record = {
        sid, name: nm, email: em, cohort: String(cohort).trim(),
        iter: iterations, salt: toB64Url(salt), check: toB64Url(await passwordCheck(pw, salt, iterations)),
        created: new Date().toISOString(),
      };
      all[sid] = record;
      save(all);
      return publicProfile(record);
    },

    /** {ok: true, profile} or {ok: false, reason: "none" | "password" | "email"}. */
    async signIn(emailInput, passwordInput) {
      const em = normalizeEmail(emailInput);
      const pw = String(passwordInput || "").trim();
      if (!em || !em.includes("@")) return { ok: false, reason: "email" };
      const a = load()[await sidFor(em)];
      if (!a) return { ok: false, reason: "none" };
      const got = await passwordCheck(pw, fromB64Url(a.salt), a.iter);
      return sameBytes(got, fromB64Url(a.check)) && pw ? { ok: true, profile: publicProfile(a) } : { ok: false, reason: "password" };
    },

    /** Removes the account record only. The caller clears the history stored under the same sid. */
    async remove(emailInput) {
      const all = load();
      const sid = await sidFor(normalizeEmail(emailInput));
      if (!all[sid]) return false;
      delete all[sid];
      save(all);
      return true;
    },
  };
}
