import { h } from "./dom.js";
import { retentionLabel, restoreRequestMailto } from "../core/retention.js";

/** Explains that the browser copy of the history is temporary and how to get it back. */
export function historyNote(config, profile) {
  const who = config.recipient_name || "U-CREW";
  return h("div", { class: "history-note" },
    h("p", null,
      `Your tests are kept in this browser for up to ${retentionLabel(config)}. They can disappear sooner if you clear your browser data, `,
      "use a private window, or switch computers. U-CREW keeps its own record of every test you email in, so nothing is lost."),
    h("p", null,
      h("a", { class: "btn", href: restoreRequestMailto(config, profile) }, `Ask ${who} to restore my history`),
      " ", h("span", { class: "fine" }, `${who} will email you a file. Load it with "Restore from file".`)));
}
