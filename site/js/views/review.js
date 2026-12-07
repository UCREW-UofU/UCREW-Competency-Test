import { h, mount, formatDate } from "../ui/dom.js";
import { overall, FLAG_LABEL } from "../core/stats.js";

const LETTERS = "ABCDEF";

export function renderReview(ctx, id) {
  const { bank, storage, root } = ctx;
  const attempt = storage.getAttempt(id);
  if (!attempt) return mount(root, h("section", { class: "narrow" }, h("h1", null, "Test not found"),
    h("a", { class: "btn", href: "#/home" }, "Back to home")));

  const titles = new Map(bank.sections.map((s) => [s.id, s.title]));
  const o = overall(attempt.answers);
  let onlyMissed = false;

  const list = h("ol", { class: "review" });
  const draw = () => {
    const shown = attempt.answers.map((a, i) => [a, i]).filter(([a]) => !onlyMissed || !a.ok);
    mount(list, shown.length ? shown.map(([a, i]) => {
      const snap = a.snap || { stem: a.q, options: [], answer: "", images: [], explanation: "" };
      const byId = new Map(snap.options.map((x) => [x.id, x]));
      const detail = snap.options.length > 0;
      return h("li", { class: `rv ${a.ok ? "rv-ok" : "rv-miss"}`, value: i + 1 },
        h("p", { class: "rv-area" }, titles.get(a.s) || a.s, " ", h("span", { class: `tag ${a.ok ? "tag-ok" : "tag-warn"}` }, a.ok ? "Correct" : "Missed"),
          a.f && h("span", { class: "tag" }, FLAG_LABEL[a.f])),
        h("p", { class: "rv-stem" }, snap.stem),
        snap.images && snap.images.length > 0 && h("div", { class: `figs figs-${snap.images.length}` },
          snap.images.map((src) => h("a", { href: `data/${src}`, target: "_blank", rel: "noopener" }, h("img", { src: `data/${src}`, alt: "Figure for this question" })))),
        !detail && h("p", { class: "fine" }, "This question has been reworded since you answered it, so the original choices aren't available."),
        detail && h("ul", { class: "rv-opts" }, (a.order && a.order.length ? a.order : snap.options.map((x) => x.id)).map((oid, k) => {
          const opt = byId.get(oid);
          const isAns = oid === snap.answer, isPick = oid === a.c;
          return h("li", { class: `${isAns ? "is-correct" : ""} ${isPick && !isAns ? "is-wrong" : ""}` },
            h("span", { class: "opt-key" }, LETTERS[k]), h("span", null, opt.text),
            isPick && h("span", { class: "pick" }, "Your answer"), isAns && !isPick && h("span", { class: "pick" }, "Correct answer"));
        })),
        snap.explanation && h("p", { class: "rv-expl" }, snap.explanation));
    }) : h("li", { class: "empty" }, "You answered everything correctly. Nothing to review."));
  };
  draw();

  mount(root,
    h("section", { class: "review-page" },
      h("h1", null, "Test with answers"),
      h("p", { class: "lede" }, `${formatDate(attempt.submittedAt)}. ${o.correct} of ${o.n} correct.`),
      h("div", { class: "actions" },
        h("label", { class: "check" },
          h("input", { type: "checkbox", onchange: (e) => { onlyMissed = e.target.checked; draw(); } }), " Show only missed questions"),
        h("a", { class: "btn quiet right", href: "#/stats" }, "Back to stats")),
      list));
}
