import { h, mount } from "../ui/dom.js";
import { AccountError, cohortOptions } from "../core/accounts.js";
import { createStorage } from "../core/storage.js";

const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;

export function renderLogin(ctx) {
  const { config, root, accounts, onSignedIn } = ctx;
  const who = config.recipient_name || "U-CREW";

  mount(document.getElementById("hero"),
    h("div", { class: "hero hero-inner-wrap" },
      h("div", { class: "hero-inner" },
        h("h1", null, "Skills challenge"),
        h("p", null, "The fundamentals every U-CREW team member knows. Open notes, no grades."))));

  const show = (mode, arg = {}) => {
    mount(root, { choose: chooseCard, signup: signUpCard, remove: removeCard }[mode](arg));
    root.querySelector("input, select, .profile-btn")?.focus();
  };
  const link = (text, mode, arg) =>
    h("button", { class: "linkbtn", type: "button", onclick: () => show(mode, typeof arg === "function" ? arg() : arg) }, text);
  const keepBox = () => h("input", { id: "f-keep", type: "checkbox", checked: true });
  const keepRow = (box) => h("label", { class: "check", for: "f-keep" }, box, " Keep me signed in on this computer");

  function chooseCard({ notice = "" } = {}) {
    const profiles = accounts.list();
    if (!profiles.length) return signUpCard({ notice });
    const keep = keepBox();
    return h("section", { class: "login-card" },
      h("h2", null, "Welcome back"),
      notice && h("div", { class: "notice", role: "status" }, notice),
      h("p", { class: "fine" }, "Pick your name to continue."),
      h("ul", { class: "profile-list" },
        profiles.map((p) => h("li", { class: "profile-row" },
          h("button", { class: "btn profile-btn", type: "button", "data-email": p.email, onclick: () => onSignedIn(p, keep.checked) },
            h("span", { class: "profile-name" }, p.name),
            h("span", { class: "profile-cohort" }, p.cohort === "Demo" ? "Practice" : p.cohort)),
          h("button", { class: "linkbtn", type: "button", "aria-label": `Remove ${p.name} from this computer`, onclick: () => show("remove", { profile: p }) }, "Remove")))),
      h("div", { class: "form" }, keepRow(keep)),
      h("p", { class: "fine" }, "New here? ", link("Create a profile", "signup")),
      h("p", { class: "fine" }, "Sharing this computer? Untick \"keep me signed in\" and sign out when you finish. Profiles have no password."));
  }

  function signUpCard({ email = "", notice = "" } = {}) {
    const error = h("p", { class: "form-error", role: "alert" });
    const name = h("input", { id: "f-name", name: "name", autocomplete: "name", required: true });
    const emailIn = h("input", { id: "f-email", name: "email", type: "email", autocomplete: "email", autocapitalize: "none", spellcheck: "false", required: true, value: email });
    const cohort = h("select", { id: "f-cohort", name: "cohort", required: true },
      h("option", { value: "" }, "Choose a semester"),
      cohortOptions(config).map((o) => h("option", { value: o.value }, o.label)));
    const keep = keepBox();
    const go = h("button", { class: "btn primary big", type: "submit" }, "Start");
    const hasProfiles = accounts.list().length > 0;

    const submit = async (event) => {
      event.preventDefault();
      error.textContent = "";
      go.disabled = true;
      try {
        const profile = await accounts.create({ name: name.value, email: emailIn.value, cohort: cohort.value });
        return onSignedIn(profile, keep.checked);
      } catch (err) {
        go.disabled = false;
        error.textContent = err instanceof AccountError ? err.message : "This browser can't save a profile. Try an up-to-date Chrome, Edge, Safari or Firefox.";
        const field = { name, email: emailIn, cohort }[err && err.code];
        if (field) field.focus();
      }
    };

    return h("section", { class: "login-card" },
      h("h2", null, "Create your profile"),
      notice && h("div", { class: "notice", role: "status" }, notice),
      h("p", { class: "fine" }, `Your profile and test history stay in this browser. Nothing is sent anywhere until you email your results to ${who}. There's no password, so use your own computer.`),
      h("form", { class: "form", onsubmit: submit, novalidate: true },
        h("label", { for: "f-name" }, "Full name"), name,
        h("label", { for: "f-email" }, "Utah email"), emailIn,
        h("p", { class: "fine" }, `Use the address you'll send your results from. ${who} matches your tests to you by this address, so type it carefully.`),
        h("label", { for: "f-cohort" }, "Semester you started at U-CREW"), cohort,
        keepRow(keep),
        error,
        h("div", { class: "actions" }, go)),
      hasProfiles && h("p", { class: "fine" }, "Already have a profile on this computer? ", link("Choose it", "choose")));
  }

  function removeCard({ profile }) {
    const mine = createStorage(undefined, profile.sid);
    const attempts = mine.getAttempts();
    const unsent = attempts.filter((a) => !a.sentAt).length;
    const lost = attempts.length
      ? `This removes ${profile.name} and ${plural(attempts.length, "test")} saved in this browser${unsent ? `, including ${plural(unsent, "test")} not emailed yet. Those can't be recovered` : ""}.`
      : `This removes ${profile.name} from this browser. No tests are saved on it.`;
    return h("section", { class: "login-card" },
      h("h2", null, "Remove this profile?"),
      h("div", { class: "notice", role: "status" }, lost),
      h("p", { class: "fine" }, `You can create the profile again with the same email. ${who} can send you a file that restores tests he has already received.`),
      h("div", { class: "actions confirm-actions" },
        h("button", { class: "btn primary", type: "button", onclick: async () => {
          mine.wipe();
          await accounts.remove(profile.email);
          show("choose", { notice: `${profile.name} was removed from this computer.` });
        } }, "Remove profile"),
        h("button", { class: "btn", type: "button", onclick: () => show("choose") }, "Cancel")));
  }

  show("choose");
}
