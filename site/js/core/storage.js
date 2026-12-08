// Everything a student sees about their own history lives in this browser's
// localStorage. Nothing is sent anywhere until they email the export.

// Each signed-in student gets their own namespace, so two people sharing a computer
// never see each other's history.
const keysFor = (ns) => {
  const p = ns ? `ucrew.${ns}.` : "ucrew.";
  return { profile: `${p}profile.v1`, attempts: `${p}attempts.v1`, progress: `${p}progress.v1` };
};

function memoryBackend() {
  const m = new Map();
  return {
    getItem: (k) => (m.has(k) ? m.get(k) : null),
    setItem: (k, v) => void m.set(k, String(v)),
    removeItem: (k) => void m.delete(k),
  };
}

export function createStorage(backend, ns = "") {
  const KEYS = keysFor(ns);
  let store = backend;
  let persistent = true;
  if (!store) {
    try {
      store = globalThis.localStorage;
      store.setItem("ucrew.probe", "1");
      store.removeItem("ucrew.probe");
    } catch {
      store = memoryBackend();
      persistent = false;
    }
  }

  const read = (key, fallback) => {
    try {
      const raw = store.getItem(key);
      return raw ? JSON.parse(raw) : fallback;
    } catch {
      return fallback;
    }
  };
  const write = (key, value) => {
    try {
      store.setItem(key, JSON.stringify(value));
      return true;
    } catch {
      return false; // quota exceeded or storage blocked
    }
  };

  return {
    persistent,
    getProfile: () => read(KEYS.profile, null),
    saveProfile: (p) => write(KEYS.profile, p),

    getAttempts: () => read(KEYS.attempts, []),
    getAttempt: (id) => read(KEYS.attempts, []).find((a) => a.id === id) || null,
    saveAttempt(attempt) {
      const all = read(KEYS.attempts, []).filter((a) => a.id !== attempt.id);
      all.push(attempt);
      return write(KEYS.attempts, all);
    },
    updateAttempt(id, patch) {
      const all = read(KEYS.attempts, []);
      const i = all.findIndex((a) => a.id === id);
      if (i < 0) return false;
      all[i] = { ...all[i], ...patch };
      return write(KEYS.attempts, all);
    },

    getProgress: () => read(KEYS.progress, null),
    saveProgress: (p) => write(KEYS.progress, p),
    clearProgress: () => store.removeItem(KEYS.progress),

    /** Delete this student's profile, tests and progress from this browser. */
    wipe() {
      for (const key of Object.values(KEYS)) store.removeItem(key);
    },

    /** Drop tests submitted before `cutoff` (a Date). Dates that can't be read are kept. Returns how many were removed. */
    prune(cutoff) {
      const all = read(KEYS.attempts, []);
      const keep = all.filter((a) => {
        const t = Date.parse(a && a.submittedAt);
        return Number.isNaN(t) || t >= cutoff.getTime();
      });
      if (keep.length === all.length) return 0;
      write(KEYS.attempts, keep);
      return all.length - keep.length;
    },

    /** A single JSON document the student can keep as a backup of their history. */
    backup: () => ({ kind: "ucrew-history", version: 1, profile: read(KEYS.profile, null), attempts: read(KEYS.attempts, []) }),
    /** Merge a backup into this browser. Returns how many attempts were new.
     *  With `cutoff` (a Date), tests older than that are left out, matching what the browser keeps. */
    restore(doc, cutoff = null) {
      if (!doc || doc.kind !== "ucrew-history" || !Array.isArray(doc.attempts)) {
        throw new Error("That file is not a U-CREW history file.");
      }
      const me = read(KEYS.profile, null);
      const owner = doc.profile && doc.profile.email ? String(doc.profile.email).toLowerCase() : null;
      if (me && owner && owner !== String(me.email).toLowerCase()) {
        throw new Error("That history file belongs to a different student.");
      }
      const existing = read(KEYS.attempts, []);
      const have = new Set(existing.map((a) => a.id));
      const inWindow = (a) => !cutoff || Number.isNaN(Date.parse(a.submittedAt)) || Date.parse(a.submittedAt) >= cutoff.getTime();
      const fresh = doc.attempts.filter((a) => a && a.id && !have.has(a.id) && inWindow(a));
      write(KEYS.attempts, existing.concat(fresh));
      if (doc.profile && !read(KEYS.profile, null)) write(KEYS.profile, doc.profile);
      return fresh.length;
    },
  };
}
