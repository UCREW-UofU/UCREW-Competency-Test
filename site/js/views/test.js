import { h, mount } from "../ui/dom.js";
import { assembleTest } from "../core/assemble.js";

const LETTERS = "ABCDEF";
const FLAGS = [
  ["k", "I knew it"],
  ["l", "I looked it up"],
  ["g", "I guessed"],
];

export function renderTest(ctx) {
  const { bank, config, storage, root, navigate, onLeave } = ctx;
  const qmap = new Map(bank.questions.map((q) => [q.id, q]));
  const sectionTitle = new Map(bank.sections.map((s) => [s.id, s.title]));

  let progress = storage.getProgress();
  if (!progress || progress.test.bankVersion === undefined) {
    const test = assembleTest(bank, storage.getAttempts());
    progress = { test, answers: [] };
    storage.saveProgress(progress);
  }
  // Skip anything that was removed from the bank since this test was drawn.
  const items = progress.test.items.filter((it) => qmap.has(it.qid));
  if (!items.length) {
    storage.clearProgress();
    return mount(root, h("section", { class: "narrow" }, h("h1", null, "No questions available"),
      h("p", null, "The question bank has no active questions yet."), h("a", { class: "btn", href: "#/home" }, "Back to home")));
  }

  let index = progress.answers.length;
  let selected = null;
  let flag = null;
  let checked = false;
  let shownAt = Date.now();

  const finish = () => {
    const submittedAt = new Date().toISOString();
    const attempt = {
      id: progress.test.id,
      seed: progress.test.seed,
      bankVersion: progress.test.bankVersion,
      startedAt: progress.test.startedAt,
      submittedAt,
      sentAt: null,
      answers: progress.answers,
    };
    storage.saveAttempt(attempt);
    storage.clearProgress();
    navigate(`#/results/${attempt.id}`);
  };

  const confirmAnswer = (q, item) => {
    const ok = selected === q.answer;
    progress.answers.push({
      q: q.id, h: q.h, s: q.s, c: selected, ok, f: flag,
      t: Math.min(3600, Math.round((Date.now() - shownAt) / 1000)),
      order: item.order,
      snap: { stem: q.stem, options: q.options, answer: q.answer, images: q.images || [], explanation: q.explanation || "" },
    });
    storage.saveProgress(progress);
    checked = true;
    if (!config.immediate_feedback) return advance();
    draw();
  };

  const advance = () => {
    index += 1;
    selected = null; flag = null; checked = false; shownAt = Date.now();
    if (index >= items.length) return finish();
    draw();
  };

  const onKey = (e) => {
    if (e.target.closest && e.target.closest("input, select, textarea")) return;
    const item = items[index];
    if (!item || e.metaKey || e.ctrlKey || e.altKey) return;
    if (!checked) {
      const i = "1234567".includes(e.key) ? Number(e.key) - 1 : "abcdef".indexOf(e.key.toLowerCase());
      if (e.key.length === 1 && i >= 0 && i < item.order.length) {
        selected = item.order[i];
        draw();
        const btn = root.querySelector(`[data-opt="${selected}"]`);
        btn && btn.focus();
      }
    } else if (e.key === "Enter") {
      e.preventDefault();
      advance();
    }
  };
  document.addEventListener("keydown", onKey);
  onLeave(() => document.removeEventListener("keydown", onKey));

  function draw() {
    const item = items[index];
    const q = qmap.get(item.qid);
    const byId = new Map(q.options.map((o) => [o.id, o]));
    const ordered = item.order.map((id) => byId.get(id));
    const last = index === items.length - 1;

    // segmented progress: one segment per section
    const segs = [];
    for (const s of bank.sections) {
      const idx = items.map((it, i) => [it, i]).filter(([it]) => it.s === s.id).map(([, i]) => i);
      if (!idx.length) continue;
      const done = idx.filter((i) => i < index || (i === index && checked)).length;
      segs.push(h("div", { class: "seg", style: `flex:${idx.length}`, title: s.title },
        h("div", { class: "seg-fill", style: `width:${(done / idx.length) * 100}%` })));
    }

    const correct = checked && selected === q.answer;
    const optionButtons = ordered.map((o, i) => {
      let state = "";
      if (checked && config.immediate_feedback) {
        if (o.id === q.answer) state = " is-correct";
        else if (o.id === selected) state = " is-wrong";
      } else if (o.id === selected) state = " is-selected";
      return h("button", {
        type: "button", class: `opt${state}`, role: "radio", "aria-checked": String(o.id === selected),
        disabled: checked, dataset: { opt: o.id },
        onclick: () => { selected = o.id; draw(); },
      }, h("span", { class: "opt-key" }, LETTERS[i]), h("span", { class: "opt-text" }, o.text));
    });

    const flagChips = FLAGS.map(([key, label]) =>
      h("button", {
        type: "button", class: `chip${flag === key ? " is-on" : ""}`, "aria-pressed": String(flag === key),
        disabled: checked, onclick: () => { flag = key; draw(); },
      }, label));

    mount(root,
      h("section", { class: "test" },
        h("div", { class: "segs", role: "progressbar", "aria-valuemin": "0", "aria-valuemax": String(items.length), "aria-valuenow": String(index) }, segs),
        h("p", { class: "where" },
          h("strong", null, `Question ${index + 1} of ${items.length}`), " ", sectionTitle.get(q.s)),
        h("h1", { class: "stem" }, q.stem),
        q.images && q.images.length > 0 && h("div", { class: `figs figs-${q.images.length}` },
          q.images.map((src) => h("a", { href: `data/${src}`, target: "_blank", rel: "noopener", title: "Open full size" },
            h("img", { src: `data/${src}`, alt: "Figure for this question" })))),
        h("div", { class: "opts", role: "radiogroup", "aria-label": "Answer choices" }, optionButtons),
        h("div", { class: "how" },
          h("span", { class: "how-label", id: "how-l" }, "How did you answer?"),
          h("div", { class: "chips", role: "group", "aria-labelledby": "how-l" }, flagChips)),
        checked && config.immediate_feedback && h("div", { class: `feedback ${correct ? "ok" : "miss"}`, role: "status" },
          h("strong", null, correct ? "Correct." : "Not quite."),
          !correct && h("span", null, ` The answer is ${LETTERS[item.order.indexOf(q.answer)]}: ${byId.get(q.answer).text}`),
          q.explanation && h("p", null, q.explanation)),
        h("div", { class: "actions" },
          checked
            ? h("button", { class: "btn primary big", id: "next", onclick: advance }, last ? "Finish test" : "Next question")
            : h("button", { class: "btn primary big", disabled: !(selected && flag), onclick: () => confirmAnswer(q, item) },
                config.immediate_feedback ? "Check answer" : last ? "Finish test" : "Next question"),
          !checked && h("span", { class: "fine" }, selected && !flag ? "Choose how you answered to continue." : "Keys: A-D to select."),
          h("a", { class: "btn quiet right", href: "#/home" }, "Save and exit")),
      ));
    const next = root.querySelector("#next");
    if (next) next.focus();
  }

  if (index >= items.length) finish();
  else draw();
}
