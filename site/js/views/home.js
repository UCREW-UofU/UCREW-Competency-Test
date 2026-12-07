import { h, mount, formatDate } from "../ui/dom.js";
import { overall, byDate } from "../core/stats.js";
import { retentionLabel, restoreRequestMailto } from "../core/retention.js";

export function renderHome(ctx) {
  const { content, storage, root, navigate, bank, config } = ctx;
  const attempts = byDate(storage.getAttempts());
  const progress = storage.getProgress();
  const unsent = attempts.filter((a) => !a.sentAt);
  const recent = attempts.slice(-3).reverse();
  const total = bank.sections.reduce((n, s) => n + Math.min(s.draw, s.count), 0);

  const startNew = () => {
    storage.clearProgress();
    navigate("#/test");
  };

  const left = h("section", { class: "panel panel-main", "aria-labelledby": "welcome-h" },
    h("h2", { id: "welcome-h" }, content.welcome.heading),
    h("p", null, content.welcome.body),
    h("ul", { class: "updates" },
      content.updates.map((u) =>
        h("li", null, h("span", { class: "upd-date" }, formatDate(u.date)), h("strong", null, u.title), h("span", null, u.body))),
    ),
    h("div", { class: "panel-foot" },
      progress
        ? [
            h("button", { class: "btn primary big", onclick: () => navigate("#/test") },
              `Resume test (${progress.answers.length} of ${progress.test.items.length} done)`),
            h("button", { class: "btn quiet", onclick: startNew }, "Start a new test instead"),
          ]
        : [
            h("button", { class: "btn primary big", onclick: startNew }, "Take test"),
            h("span", { class: "fine" }, `${total} questions, about 25 minutes. Open notes.`),
          ],
    ),
  );

  const right = h("aside", { class: "panel panel-side", "aria-labelledby": "recent-h" },
    h("h2", { id: "recent-h" }, "Recent tests"),
    recent.length
      ? h("ul", { class: "recent" },
          recent.map((a) => {
            const o = overall(a.answers);
            return h("li", null,
              h("a", { href: `#/results/${a.id}` }, formatDate(a.submittedAt)),
              h("span", { class: "recent-score" }, `${o.correct} of ${o.n}`),
              a.sentAt ? h("span", { class: "tag tag-ok" }, "Sent") : h("a", { class: "tag tag-warn", href: `#/results/${a.id}` }, "Not sent"));
          }))
      : [h("p", { class: "empty" }, "No tests yet. Your results will show up here."),
         h("p", { class: "fine" }, "Taken it before? ", h("a", { href: restoreRequestMailto(config, storage.getProfile() || ctx.profile) }, `Ask ${config.recipient_name || "U-CREW"} to restore your history`), ". Got a file back? ", h("a", { href: "#/stats" }, "Load a history file"), ".")],
    recent.length > 0 && h("p", { class: "fine" }, `Kept in this browser for up to ${retentionLabel(config)}. `, h("a", { href: "#/stats" }, "Details and backup"), "."),
    h("div", { class: "panel-foot" },
      h("a", { class: "btn", href: "#/stats" }, "Full stats")),
  );

  mount(root,
    unsent.length > 0 && h("div", { class: "notice", role: "status" },
      h("strong", null, unsent.length === 1 ? "One test hasn't been sent to U-CREW." : `${unsent.length} tests haven't been sent to U-CREW.`),
      " Open it and email the export so your results count. ",
      h("a", { href: `#/results/${unsent[unsent.length - 1].id}` }, "Send results")),
    h("div", { class: "home-grid" }, left, right),
  );
}
