// Sign-in against the encrypted roster (site/roster.json), built by tools/build_roster.py.
//
// This is friction, not security. The roster only holds, for each student, a lookup
// tag and an AES-GCM blob (name, email, cohort) that opens with the right username and
// password. A wrong password simply fails to decrypt. Nothing is sent anywhere.

const enc = new TextEncoder();
const dec = new TextDecoder();

export const normalizeUser = (u) => String(u || "").trim().toLowerCase();

function fromB64(text) {
  const bin = atob(text.replace(/-/g, "+").replace(/_/g, "/"));
  return Uint8Array.from(bin, (c) => c.charCodeAt(0));
}

function toB64Url(bytes) {
  let bin = "";
  for (const b of bytes) bin += String.fromCharCode(b);
  return btoa(bin).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

async function lookupTag(rosterSalt, username) {
  const key = await crypto.subtle.importKey("raw", rosterSalt, { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  const mac = new Uint8Array(await crypto.subtle.sign("HMAC", key, enc.encode("u:" + username)));
  return toB64Url(mac.slice(0, 16));
}

async function deriveKey(password, entrySalt, username, iterations) {
  const salt = new Uint8Array([...entrySalt, ...enc.encode("|" + username)]);
  const base = await crypto.subtle.importKey("raw", enc.encode(password), "PBKDF2", false, ["deriveKey"]);
  return crypto.subtle.deriveKey(
    { name: "PBKDF2", hash: "SHA-256", salt, iterations },
    base, { name: "AES-GCM", length: 256 }, false, ["decrypt"],
  );
}

/** Returns {sid, name, email, cohort} for a correct username and password, otherwise null. */
export async function signIn(roster, usernameInput, passwordInput) {
  const username = normalizeUser(usernameInput);
  const password = String(passwordInput || "").trim();
  if (!username || !password || !roster || !Array.isArray(roster.entries)) return null;
  const tag = await lookupTag(fromB64(roster.salt), username);
  const entry = roster.entries.find((e) => e.t === tag);
  if (!entry) return null;
  try {
    const key = await deriveKey(password, fromB64(entry.s), username, roster.iter);
    const plain = await crypto.subtle.decrypt({ name: "AES-GCM", iv: fromB64(entry.iv) }, key, fromB64(entry.c));
    const profile = JSON.parse(dec.decode(plain));
    return profile && profile.sid && profile.email ? profile : null;
  } catch {
    return null; // wrong password: the authentication tag does not match
  }
}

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
