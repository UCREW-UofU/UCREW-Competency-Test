// Profiles live in this browser only. A student creates one with a name, a @utah.edu
// email and the semester they started. There is no password and nothing is sent anywhere.
//
// This is a convenience, not security. Anyone who opens the site in the same browser can
// pick any profile saved there, so it assumes people use their own computers. Creed's
// workbook is the permanent record, and a student's email ties both together.

export const PRACTICE_COHORT = "Demo"; // ingest.py skips this cohort unless asked
const ACCOUNTS_KEY = "ucrew.accounts.v1";
const TERMS = ["Spring", "Summer", "Fall"];
const enc = new TextEncoder();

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

/** A stable id for a student, derived from their email. It names their history in this browser. */
export async function sidFor(email) {
  const digest = new Uint8Array(await crypto.subtle.digest("SHA-256", enc.encode("ucrew:" + normalizeEmail(email))));
  return "u" + [...digest.slice(0, 8)].map((b) => b.toString(16).padStart(2, "0")).join("");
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

// Only these fields leave this module; records saved by older versions may carry extras.
const publicProfile = (a) => ({ sid: a.sid, name: a.name, email: a.email, cohort: a.cohort });

export function createAccounts(backend, { domain = "utah.edu" } = {}) {
  const { store, persistent } = pickBackend(backend);
  const load = () => {
    try { return JSON.parse(store.getItem(ACCOUNTS_KEY)) || {}; } catch { return {}; }
  };
  const save = (all) => {
    try { store.setItem(ACCOUNTS_KEY, JSON.stringify(all)); } catch {
      throw new AccountError("storage", "This browser won't save profiles (private window?). Try a normal window.");
    }
  };

  return {
    persistent,

    /** Every profile saved in this browser, by name. */
    list: () => Object.values(load()).map(publicProfile).sort((a, b) => a.name.localeCompare(b.name)),

    /** {sid, name, email, cohort} for a profile saved in this browser, otherwise null. */
    async find(emailInput) {
      const a = load()[await sidFor(normalizeEmail(emailInput))];
      return a ? publicProfile(a) : null;
    },

    /** Saves the profile and returns it. Throws AccountError with a message to show. */
    async create({ name, email, cohort }) {
      const nm = cleanName(name);
      const em = normalizeEmail(email);
      if (nm.length < 2) throw new AccountError("name", "Enter your full name.");
      const bad = emailProblem(em, domain);
      if (bad) throw new AccountError("email", bad);
      if (!String(cohort || "").trim()) throw new AccountError("cohort", "Choose the semester you started at U-CREW.");
      const all = load();
      const sid = await sidFor(em);
      if (all[sid]) throw new AccountError("exists", "A profile for that email is already on this computer. Choose it from the list.");
      all[sid] = { sid, name: nm, email: em, cohort: String(cohort).trim(), created: new Date().toISOString() };
      save(all);
      return publicProfile(all[sid]);
    },

    /** Removes the profile record only. The caller clears the history stored under the same sid. */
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
