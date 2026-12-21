// How long a student's history stays in their browser, and how they ask U-CREW for a copy.
// U-CREW's own workbook is the permanent record; the browser copy is a convenience.

export function historyMonths(config) {
  const m = Number(config && config.history_months);
  return Number.isFinite(m) && m > 0 ? Math.round(m) : 24;
}

/** Tests submitted before this date are no longer kept in the browser. */
export function cutoffDate(config, now = new Date()) {
  const d = new Date(now);
  d.setMonth(d.getMonth() - historyMonths(config));
  return d;
}

export function retentionLabel(config) {
  const m = historyMonths(config);
  if (m % 12 !== 0) return `${m} months`;
  const y = m / 12;
  return y === 1 ? "one year" : y === 2 ? "two years" : `${y} years`;
}

/** A mailto: link a student uses to ask for their history file. */
export function restoreRequestMailto(config, profile) {
  const who = config.recipient_name || "U-CREW";
  const lines = [
    `Hi ${who},`,
    "",
    "Please send me my U-CREW skills challenge history file so I can restore it.",
    "",
    profile && profile.name ? `Name: ${profile.name}` : null,
    profile && profile.email ? `Email: ${profile.email}` : null,
    profile && profile.cohort ? `Cohort: ${profile.cohort}` : null,
    "",
    "Thanks",
  ].filter((l) => l !== null);
  const subject = `${config.email_subject_prefix || "UCREW skills challenge"}: history restore request`;
  return `mailto:${config.export_email}?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(lines.join("\n"))}`;
}
