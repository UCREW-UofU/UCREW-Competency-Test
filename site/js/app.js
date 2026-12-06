import { h, mount } from "./ui/dom.js";
import { createStorage } from "./core/storage.js";
import { renderSetup } from "./views/setup.js";
import { renderHome } from "./views/home.js";
import { renderTest } from "./views/test.js";
import { renderResults } from "./views/results.js";
import { renderStats } from "./views/stats.js";
import { renderReview } from "./views/review.js";

const root = document.getElementById("main");
const bar = document.getElementById("bar");
const storage = createStorage();
let cleanups = [];

const ctx = {
  root,
  storage,
  bank: null,
  config: null,
  content: null,
  navigate: (hash) => { location.hash = hash; },
  onLeave: (fn) => cleanups.push(fn),
};

async function loadJson(url) {
  const res = await fetch(url, { cache: "no-cache" });
  if (!res.ok) throw new Error(`${url}: ${res.status}`);
  return res.json();
}

function drawBar() {
  const profile = storage.getProfile();
  mount(bar,
    h("a", { class: "brand", href: "#/home", "aria-label": "U-CREW competency test home" },
      h("span", { class: "brand-mark" }, "U-CREW"), h("span", { class: "brand-name" }, "Competency test")),
    profile && h("div", { class: "who" },
      h("span", null, profile.name), h("span", { class: "who-cohort" }, profile.cohort),
      h("a", { href: "#/setup" }, "Edit details")),
  );
}

function route() {
  cleanups.forEach((fn) => fn());
  cleanups = [];
  const [, name = "home", arg] = (location.hash || "#/home").split("/");
  const profile = storage.getProfile();
  drawBar();
  if (!storage.persistent) {
    // Private browsing: history can't be kept between visits.
  }
  const needsProfile = name !== "setup";
  if (needsProfile && !profile) return renderSetup(ctx);

  switch (name) {
    case "setup": renderSetup(ctx); break;
    case "test": renderTest(ctx); break;
    case "results": renderResults(ctx, arg); break;
    case "stats": renderStats(ctx); break;
    case "review": renderReview(ctx, arg); break;
    default: renderHome(ctx);
  }
  if (!storage.persistent) {
    root.prepend(h("div", { class: "notice", role: "status" },
      "This browser is blocking storage (private window?). Your history won't be saved between visits, so email your results right after each test."));
  }
  window.scrollTo(0, 0);
}

async function boot() {
  try {
    [ctx.bank, ctx.config, ctx.content] = await Promise.all([
      loadJson("data/bank.json"), loadJson("config.json"), loadJson("content/updates.json"),
    ]);
  } catch (err) {
    drawBar();
    mount(root, h("section", { class: "narrow" },
      h("h1", null, "The test didn't load"),
      h("p", null, "The question bank could not be loaded. Check your connection and reload the page. If it keeps happening, tell Creed."),
      h("button", { class: "btn", onclick: () => location.reload() }, "Reload"),
      h("p", { class: "fine" }, String(err.message || err))));
    return;
  }
  window.addEventListener("hashchange", route);
  route();
}

boot();
