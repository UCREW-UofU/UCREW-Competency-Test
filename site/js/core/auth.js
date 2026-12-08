// Who is signed in on this computer. Accounts themselves are in accounts.js.
//
// The session holds the profile {sid, name, email, cohort}. It lives in sessionStorage
// (this tab) and, if "keep me signed in" was ticked, in localStorage (this computer).

const SESSION_KEY = "ucrew.session.v1";

function pick(kind) {
  try {
    const s = globalThis[kind];
    s.setItem("ucrew.probe", "1");
    s.removeItem("ucrew.probe");
    return s;
  } catch {
    return null;
  }
}

/** The signed-in profile for this tab, or for this computer if "keep me signed in" was ticked. */
export function loadSession() {
  for (const kind of ["sessionStorage", "localStorage"]) {
    try {
      const raw = pick(kind)?.getItem(SESSION_KEY);
      if (raw) {
        const p = JSON.parse(raw);
        if (p && p.sid && p.email) return p;
      }
    } catch { /* ignore */ }
  }
  return null;
}

export function saveSession(profile, keep) {
  const text = JSON.stringify(profile);
  pick("sessionStorage")?.setItem(SESSION_KEY, text);
  if (keep) pick("localStorage")?.setItem(SESSION_KEY, text);
}

export function clearSession() {
  for (const kind of ["sessionStorage", "localStorage"]) pick(kind)?.removeItem(SESSION_KEY);
}
