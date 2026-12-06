// Everything a student sees about their own history lives in this browser's
// localStorage. Nothing is sent anywhere until they email the export.

const KEYS = {
  profile: "ucrew.profile.v1",
  attempts: "ucrew.attempts.v1",
  progress: "ucrew.progress.v1",
};

function memoryBackend() {
  const m = new Map();
  return {
    getItem: (k) => (m.has(k) ? m.get(k) : null),
    setItem: (k, v) => void m.set(k, String(v)),
    removeItem: (k) => void m.delete(k),
  };
}

export function createStorage(backend) {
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

    /** A single JSON document the student can keep as a backup of their history. */
    backup: () => ({ kind: "ucrew-history", version: 1, profile: read(KEYS.profile, null), attempts: read(KEYS.attempts, []) }),
    /** Merge a backup into this browser. Returns how many attempts were new. */
    restore(doc) {
      if (!doc || doc.kind !== "ucrew-history" || !Array.isArray(doc.attempts)) {
        throw new Error("That file is not a U-CREW history backup.");
      }
      const existing = read(KEYS.attempts, []);
      const have = new Set(existing.map((a) => a.id));
      const fresh = doc.attempts.filter((a) => a && a.id && !have.has(a.id));
      write(KEYS.attempts, existing.concat(fresh));
      if (doc.profile && !read(KEYS.profile, null)) write(KEYS.profile, doc.profile);
      return fresh.length;
    },
  };
}
