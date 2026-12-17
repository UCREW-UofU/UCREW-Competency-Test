// Builds the results export that students email to U-CREW.
//
// Format (schema 1): a JSON object. It is shipped two ways:
//   1. as a downloaded .json file (attach to the email), and
//   2. as a compressed text "code" (gzip -> base64url) pasted in the email body.
// analytics/ingest.py accepts either.

export const SCHEMA = 1;
export const CODE_BEGIN = "-----BEGIN UCREW RESULTS-----";
export const CODE_END = "-----END UCREW RESULTS-----";
const MAX_MAILTO = 1900; // stay under common mail-client URL limits

export function buildExport(profile, attempt) {
  return {
    schema: SCHEMA,
    app: "ucrew-skills-challenge",
    attempt_id: attempt.id,
    name: profile.name,
    email: profile.email.trim().toLowerCase(),
    cohort: profile.cohort,
    started_at: attempt.startedAt,
    submitted_at: attempt.submittedAt,
    bank_version: attempt.bankVersion,
    // q = question id, h = question content hash, s = section, c = chosen option id,
    // ok = correct (1/0), f = k(new)/l(ooked up)/g(uessed), t = seconds on question,
    // o = the order the options were shown in (option ids joined, e.g. "CABD")
    answers: attempt.answers.map((a) => ({
      q: a.q,
      h: a.h,
      s: a.s,
      c: a.c,
      ok: a.ok ? 1 : 0,
      f: a.f,
      t: a.t,
      o: Array.isArray(a.order) ? a.order.join("") : "",
    })),
  };
}

function toBase64Url(bytes) {
  let bin = "";
  for (let i = 0; i < bytes.length; i += 0x8000) {
    bin += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
  }
  return btoa(bin).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

function fromBase64Url(text) {
  const b64 = text.replace(/-/g, "+").replace(/_/g, "/");
  const bin = atob(b64 + "=".repeat((4 - (b64.length % 4)) % 4));
  return Uint8Array.from(bin, (c) => c.charCodeAt(0));
}

async function pump(stream, bytes) {
  const writer = stream.writable.getWriter();
  writer.write(bytes);
  writer.close();
  return new Uint8Array(await new Response(stream.readable).arrayBuffer());
}

/** "UCREW1." + base64url(gzip(minified JSON)). Falls back to uncompressed "UCREW0." */
export async function encodeCode(exportObj) {
  const raw = new TextEncoder().encode(JSON.stringify(exportObj));
  if (typeof CompressionStream === "undefined") return "UCREW0." + toBase64Url(raw);
  return "UCREW1." + toBase64Url(await pump(new CompressionStream("gzip"), raw));
}

export async function decodeCode(code) {
  const clean = code.replace(/\s+/g, "");
  const [tag, body] = [clean.slice(0, 7), clean.slice(7)];
  const bytes = fromBase64Url(body);
  if (tag === "UCREW0.") return JSON.parse(new TextDecoder().decode(bytes));
  if (tag === "UCREW1.") {
    return JSON.parse(new TextDecoder().decode(await pump(new DecompressionStream("gzip"), bytes)));
  }
  throw new Error("Not a UCREW results code");
}

export function wrapCode(code, width = 72) {
  const lines = [];
  for (let i = 0; i < code.length; i += width) lines.push(code.slice(i, i + width));
  return [CODE_BEGIN, ...lines, CODE_END].join("\n");
}

export function exportFilename(exportObj) {
  const stamp = (exportObj.submitted_at || "").replace(/[-:]/g, "").slice(0, 13).replace("T", "-");
  const who = exportObj.email.split("@")[0].replace(/[^a-z0-9._-]/g, "");
  return `ucrew-results_${who}_${stamp}.json`;
}

export function mailSubject(config, exportObj) {
  const day = (exportObj.submitted_at || "").slice(0, 10);
  return `${config.email_subject_prefix || "UCREW skills challenge results"} - ${exportObj.name} - ${exportObj.cohort} - ${day}`;
}

/**
 * mailto: links cannot attach files, so the body carries the results code
 * (works without an attachment). If the code makes the link too long, the body
 * asks the student to attach the downloaded file instead.
 */
export function buildMailto(config, exportObj, code) {
  const head = [
    `Hi ${config.recipient_name || "there"},`,
    "",
    `Here are my skills challenge results.`,
    "",
    "Please keep the file attached to this email (if it isn't, attach the .json file that just downloaded).",
    "",
  ];
  const mk = (bodyLines) =>
    `mailto:${config.export_email}?subject=${encodeURIComponent(mailSubject(config, exportObj))}` +
    `&body=${encodeURIComponent(bodyLines.join("\r\n"))}`;
  const withCode = mk([...head, "Backup copy of my results (do not edit):", "", wrapCode(code), "", exportObj.name]);
  if (withCode.length <= MAX_MAILTO) return { url: withCode, codeIncluded: true };
  return { url: mk([...head, exportObj.name]), codeIncluded: false };
}
