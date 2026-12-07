import { h, mount, formatDate, download } from "../ui/dom.js";
import { stepLine } from "../ui/charts.js";
import { historyNote } from "../ui/history_note.js";
import { cutoffDate, retentionLabel } from "../core/retention.js";
import { aggregate, sectionHistory, level, LEVELS, pct, overall, byDate } from "../core/stats.js";

export function renderStats(ctx) {
  const { bank, config, storage, root, navigate } = ctx;
  const attempts = byDate(storage.getAttempts());
  const agg = aggregate(attempts);
  const th = config.proficiency;

  const rows = bank.sections.map((s) => {
    const a = agg[s.id];
    const series = sectionHistory(attempts, s.id);
    const p = a ? pct(a.correct, a.n) : null;
    const lv = a ? level(p, th) : null;
    const change = series.length > 1 ? series[series.length - 1].pct - series[0].pct : null;
    return h("tr", null,
      h("th", { scope: "row" }, s.title),
      h("td", { class: "num" }, a ? a.n : "-"),
      h("td", { class: "num" }, a ? `${p}%` : "-"),
      h("td", { class: "trend" }, stepLine(series),
        change !== null && h("span", { class: `delta ${change >= 0 ? "up" : "down"}` }, `${change >= 0 ? "+" : ""}${change} pts`)),
      h("td", null, lv ? h("span", { class: `tag tag-${lv}` }, LEVELS[lv]) : h("span", { class: "fine" }, "Not seen yet")));
  });

  const restore = h("input", { type: "file", accept: "application/json,.json", class: "visually-hidden", id: "restore",
    onchange: async (e) => {
      const file = e.target.files[0];
      if (!file) return;
      try { const n = storage.restore(JSON.parse(await file.text()), cutoffDate(config)); note.textContent = `Restored ${n} new test(s).`; setTimeout(() => renderStats(ctx), 600); }
      catch (err) { note.textContent = err.message; }
    } });
  const note = h("span", { class: "fine", role: "status" });

  mount(root,
    h("section", { class: "stats" },
      h("h1", null, "Your history"),
      attempts.length === 0
        ? h("p", { class: "empty" }, "No completed tests yet. Take one and your progress by area will appear here.")
        : h("p", { class: "lede" }, `${attempts.length} ${attempts.length === 1 ? "test" : "tests"} completed. Trend lines show accuracy test by test, oldest on the left.`),
      h("div", { class: "stats-grid" },
        h("div", { class: "panel panel-main" },
          h("h2", null, "Proficiency by area"),
          h("div", { class: "table-wrap" },
            h("table", { class: "data" },
              h("thead", null, h("tr", null, ["Area", "Questions", "Accuracy", "Trend", "Level"].map((c, i) => h("th", { scope: "col", class: i === 1 || i === 2 ? "num" : "" }, c)))),
              h("tbody", null, rows)))),
        h("aside", { class: "panel panel-side" },
          h("h2", null, "Past tests"),
          attempts.length
            ? h("ul", { class: "recent" }, attempts.slice().reverse().map((a) => {
                const o = overall(a.answers);
                return h("li", null, h("a", { href: `#/review/${a.id}` }, formatDate(a.submittedAt)),
                  h("span", { class: "recent-score" }, `${o.correct} of ${o.n}`),
                  a.sentAt ? h("span", { class: "tag tag-ok" }, "Sent") : h("a", { class: "tag tag-warn", href: `#/results/${a.id}` }, "Not sent"));
              }))
            : h("p", { class: "empty" }, "Nothing yet."))),
      h("div", { class: "backup" },
        h("h2", null, "Where your history lives"),
        historyNote(config, storage.getProfile() || ctx.profile),
        h("div", { class: "actions" },
          h("button", { class: "btn", onclick: () => download(`ucrew-history_${new Date().toISOString().slice(0, 10)}.json`, JSON.stringify(storage.backup())) }, "Download backup"),
          h("label", { class: "btn", for: "restore" }, "Restore from file"), restore, note),
        h("p", { class: "fine" }, `Restoring only brings back tests from the last ${retentionLabel(config)}.`)),
      h("div", { class: "actions" }, h("a", { class: "btn quiet", href: "#/home" }, "Back to home"))));
}
