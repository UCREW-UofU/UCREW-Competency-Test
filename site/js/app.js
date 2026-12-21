import { h, mount } from "./ui/dom.js";
import { createStorage } from "./core/storage.js";
import { createAccounts } from "./core/accounts.js";
import { renderLogin } from "./views/login.js";
import { cutoffDate } from "./core/retention.js";
import { loadSession, saveSession, clearSession } from "./core/auth.js";
import { renderHome } from "./views/home.js";
import { renderTest } from "./views/test.js";
import { renderResults } from "./views/results.js";
import { renderStats } from "./views/stats.js";
import { renderReview } from "./views/review.js";

const root = document.getElementById("main");
const bar = document.getElementById("bar");
let cleanups = [];

const ctx = {
  root,
  storage: null, // created at sign-in, one namespace per student
  bank: null,
  config: null,
  content: null,
  accounts: null, // created at boot, once the config is loaded
  navigate: (hash) => { location.hash = hash; },
  onLeave: (fn) => cleanups.push(fn),
  onSignedIn(profile, keep) {
    saveSession(profile, keep);
    useStudent(profile);
    goHome();
  },
};

// Changing the hash fires "hashchange" (which calls route); only call route directly when it won't.
function goHome() {
  if (location.hash === "#/home") route();
  else location.hash = "#/home";
}

function useStudent(profile) {
  ctx.storage = createStorage(undefined, profile.sid);
  ctx.profile = profile; // fallback if browser storage is wiped while this tab stays signed in
  ctx.storage.saveProfile(profile); // the profile is the source of truth for name, email and cohort
  if (ctx.config) ctx.storage.prune(cutoffDate(ctx.config)); // history older than the retention window is dropped from this browser
}

function signOut() {
  clearSession();
  ctx.storage = null;
  ctx.profile = null;
  goHome();
}

async function loadJson(url) {
  const res = await fetch(url, { cache: "no-cache" });
  if (!res.ok) throw new Error(`${url}: ${res.status}`);
  return res.json();
}

function drawBar() {
  const profile = ctx.storage && ctx.storage.getProfile();
  mount(bar,
    h("a", { class: "brand", href: "#/home", "aria-label": "U-CREW skills challenge home" },
      h("img", { class: "brand-logo", src: "assets/ucrew-logo.svg", alt: "U-CREW, Utah Center for Renewables, Efficiency & Workforce, University of Utah" }),
      h("span", { class: "brand-name" }, "Skills challenge")),
    profile && h("div", { class: "who" },
      h("span", null, profile.name), h("span", { class: "who-cohort" }, profile.cohort),
      h("button", { class: "linkbtn", type: "button", onclick: signOut }, "Sign out")),
  );
}

function route() {
  cleanups.forEach((fn) => fn());
  cleanups = [];
  document.getElementById("hero").replaceChildren();
  const [, name = "home", arg] = (location.hash || "#/home").split("/");
  drawBar();
  if (!ctx.storage) return renderLogin(ctx);
  const storage = ctx.storage;

  switch (name) {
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
  ctx.accounts = createAccounts(undefined, { domain: ctx.config.email_domain || "utah.edu" });
  const session = loadSession();
  if (session) useStudent(session);
  window.addEventListener("hashchange", route);
  route();
}

boot();
