import { h, mount } from "../ui/dom.js";
import { signIn } from "../core/auth.js";

export function renderLogin(ctx) {
  const { config, root, roster, onSignedIn } = ctx;
  const error = h("p", { class: "form-error", role: "alert" });
  const user = h("input", { id: "f-user", name: "username", autocomplete: "username", autocapitalize: "none", spellcheck: "false", required: true });
  const pass = h("input", { id: "f-pass", name: "password", type: "password", autocomplete: "current-password", required: true });
  const keep = h("input", { id: "f-keep", type: "checkbox" });
  const go = h("button", { class: "btn primary big", type: "submit" }, "Sign in");

  const submit = async (event) => {
    event.preventDefault();
    error.textContent = "";
    go.disabled = true;
    go.textContent = "Signing in...";
    let profile = null;
    try {
      profile = await signIn(roster, user.value, pass.value);
    } catch {
      error.textContent = "This browser can't run the sign-in check. Try an up-to-date Chrome, Edge, Safari or Firefox.";
    }
    go.disabled = false;
    go.textContent = "Sign in";
    if (profile) return onSignedIn(profile, keep.checked);
    if (!error.textContent) error.textContent = "That username and password don't match. Check for typos and try again.";
    pass.value = "";
    pass.focus();
  };

  const empty = !roster || !roster.entries || roster.entries.length === 0;
  mount(document.getElementById("hero"),
    h("div", { class: "hero hero-inner-wrap" },
      h("div", { class: "hero-inner" },
        h("h1", null, "Competency test"),
        h("p", null, "The fundamentals every U-CREW team member knows. Open notes, no grades."))));
  mount(root,
    h("section", { class: "login-card" },
      h("h2", null, "Sign in"),
      empty && h("div", { class: "notice", role: "status" }, "Sign-in isn't set up yet (the student list is empty). Tell Creed."),
      h("p", { class: "fine" }, "Use the username and password Creed gave you. They keep your test history attached to you."),
      h("form", { class: "form", onsubmit: submit, novalidate: true },
        h("label", { for: "f-user" }, "Username"), user,
        h("label", { for: "f-pass" }, "Password"), pass,
        h("label", { class: "check", for: "f-keep" }, keep, " Keep me signed in on this computer"),
        error,
        h("div", { class: "actions" }, go)),
      h("p", { class: "fine" },
        "Lost your sign-in? ",
        h("a", { href: `mailto:${config.export_email}?subject=${encodeURIComponent("UCREW competency test sign-in")}` }, `Email ${config.recipient_name || "U-CREW"}`),
        ". Don't tick \"keep me signed in\" on a shared computer.")));
  user.focus();
}
