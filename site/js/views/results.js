import { h, mount, download, formatDate } from "../ui/dom.js";
import { meter } from "../ui/charts.js";
import { retentionLabel } from "../core/retention.js";
import { scoreBySection, overall, level, LEVELS, pct } from "../core/stats.js";
import { buildExport, encodeCode, buildMailto, exportFilename, wrapCode } from "../core/export.js";

export function renderResults(ctx, id) {
  const { bank, config, storage, root } = ctx;
  const attempt = storage.getAttempt(id);
  const profile = storage.getProfile();
  if (!attempt || !profile) return mount(root, h("section", { class: "narrow" }, h("h1", null, "Test not found"),
    h("p", null, "This test isn't saved in this browser."), h("a", { class: "btn", href: "#/home" }, "Back to home")));

  const th = config.proficiency;
  const by = scoreBySection(attempt.answers);
  const total = overall(attempt.answers);
  const first = profile.name.split(/\s+/)[0];
  const exportObj = buildExport(profile, attempt);
  let code = null;
  let step = { downloaded: false, mailOpened: false };

  const rows = bank.sections.filter((s) => by[s.id]).map((s) => {
    const r = by[s.id];
    const p = pct(r.correct, r.n);
    const lv = level(p, th);
    return h("li", { class: "prof-row" },
      h("span", { class: "prof-name" }, s.title),
      meter(p, th, lv),
      h("span", { class: "prof-score" }, `${r.correct} of ${r.n}`),
      h("span", { class: `tag tag-${lv}` }, LEVELS[lv]));
  });

  const saveFile = () => download(exportFilename(exportObj), JSON.stringify(exportObj, null, 2));
  const sendPanel = h("section", { class: "send", "aria-labelledby": "send-h" });
  const drawSend = () => {
    const sent = !!storage.getAttempt(id).sentAt;
    const mail = code ? buildMailto(config, exportObj, code) : null;
    const needsFile = !!mail && !mail.codeIncluded;
    mount(sendPanel,
      h("h2", { id: "send-h" }, sent ? "Results sent" : "Send your results to U-CREW"),
      sent
        ? h("p", null, `Thanks. Marked as sent on ${formatDate(storage.getAttempt(id).sentAt)}. U-CREW keeps this one on record; your copy here stays for up to ${retentionLabel(config)}. You can send again if you need to.`)
        : h("p", null, "Your results only reach us when you email them. It takes about a minute."),
      h("ol", { class: "steps" },
        // The file is only needed when the results code doesn't fit in the email.
        needsFile && h("li", null,
          h("button", { class: "btn", onclick: () => { saveFile(); step.downloaded = true; drawSend(); } }, "Download results file"),
          step.downloaded && h("span", { class: "tag tag-ok" }, "Downloaded")),
        h("li", null,
          h("a", { class: `btn${mail ? "" : " is-disabled"}`, href: mail ? mail.url : "#", "aria-disabled": String(!mail),
            onclick: () => { step.mailOpened = true; setTimeout(drawSend, 50); } }, `Open email to ${config.recipient_name || "U-CREW"}`),
          h("span", { class: "fine" }, needsFile ? "Attach the file you downloaded, then press send." : "Your results are already in the message. Just press send.")),
        h("li", null,
          h("button", { class: "btn primary", disabled: sent, onclick: () => {
            storage.updateAttempt(id, { sentAt: new Date().toISOString() }); drawSend();
          } }, "I sent it"))),
      h("details", { class: "alt" },
        h("summary", null, "Email won't open?"),
        h("p", null, `Copy this code into a new email to ${config.export_email}. Subject: ${config.email_subject_prefix}.`),
        h("textarea", { readonly: true, rows: 5, onfocus: (e) => e.target.select() }, code ? wrapCode(code) : "Preparing..."),
        h("button", { class: "btn", onclick: async (e) => {
          try { await navigator.clipboard.writeText(wrapCode(code)); e.target.textContent = "Copied"; } catch { e.target.textContent = "Select the text and copy it"; }
        } }, "Copy code"),
        !needsFile && h("button", { class: "btn quiet", onclick: saveFile }, "Or download a results file to attach")),
    );
  };
  drawSend();
  encodeCode(exportObj).then((c) => { code = c; drawSend(); });

  mount(root,
    h("section", { class: "results" },
      h("h1", null, `Nice work, ${first}.`),
      h("p", { class: "lede" }, `You answered ${total.correct} of ${total.n} correctly. Here is how that breaks down by area.`),
      h("ul", { class: "prof" }, rows),
      h("p", { class: "fine" }, `Bars show accuracy. Ticks mark ${th.developing}% and ${th.strong}%. The aim is to find what to learn next, not to pass or fail.`),
      sendPanel,
      h("div", { class: "actions" },
        h("a", { class: "btn", href: `#/review/${id}` }, "Review answers"),
        h("a", { class: "btn quiet", href: "#/home" }, "Back to home"))));
}
