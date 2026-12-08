import { h, mount } from "../ui/dom.js";
import { AccountError, MIN_PASSWORD, cohortOptions } from "../core/accounts.js";
import { createStorage } from "../core/storage.js";

const SIGN_IN_ERRORS = {
  email: "Enter the email address you signed up with.",
  none: "There's no account for that email on this computer. If this is your first time here, create an account.",
  password: "That password doesn't match. Check for typos, or reset it below.",
  browser: "This browser can't run the sign-in check. Try an up-to-date Chrome, Edge, Safari or Firefox.",
};

const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;

export function renderLogin(ctx) {
  const { config, root, accounts, onSignedIn } = ctx;
  const who = config.recipient_name || "U-CREW";

  mount(document.getElementById("hero"),
    h("div", { class: "hero hero-inner-wrap" },
      h("div", { class: "hero-inner" },
        h("h1", null, "Competency test"),
        h("p", null, "The fundamentals every U-CREW team member knows. Open notes, no grades."))));

  const show = (mode, prefill = {}) => {
    mount(root, { signin: signInCard, signup: signUpCard, reset: resetCard }[mode](prefill));
    root.querySelector("input, select")?.focus();
  };
  const link = (text, mode, prefill) =>
    h("button", { class: "linkbtn", type: "button", onclick: () => show(mode, typeof prefill === "function" ? prefill() : prefill) }, text);
  const busy = (button, label, working) => (on) => { button.disabled = on; button.textContent = on ? working : label; };

  function signInCard({ email = "", notice = "" } = {}) {
    const error = h("p", { class: "form-error", role: "alert" });
    const emailIn = h("input", { id: "f-email", name: "email", type: "email", autocomplete: "username", autocapitalize: "none", spellcheck: "false", required: true, value: email });
    const pass = h("input", { id: "f-pass", name: "password", type: "password", autocomplete: "current-password", required: true });
    const keep = h("input", { id: "f-keep", type: "checkbox" });
    const go = h("button", { class: "btn primary big", type: "submit" }, "Sign in");
    const setBusy = busy(go, "Sign in", "Signing in...");

    const submit = async (event) => {
      event.preventDefault();
      error.textContent = "";
      setBusy(true);
      let res;
      try { res = await accounts.signIn(emailIn.value, pass.value); } catch { res = { ok: false, reason: "browser" }; }
      setBusy(false);
      if (res.ok) return onSignedIn(res.profile, keep.checked);
      error.textContent = SIGN_IN_ERRORS[res.reason] || SIGN_IN_ERRORS.password;
      if (res.reason === "password") { pass.value = ""; pass.focus(); }
    };

    return h("section", { class: "login-card" },
      h("h2", null, "Sign in"),
      notice && h("div", { class: "notice", role: "status" }, notice),
      h("form", { class: "form", onsubmit: submit, novalidate: true },
        h("label", { for: "f-email" }, "Email"), emailIn,
        h("label", { for: "f-pass" }, "Password"), pass,
        h("label", { class: "check", for: "f-keep" }, keep, " Keep me signed in on this computer"),
        error,
        h("div", { class: "actions" }, go)),
      h("p", { class: "fine" }, "First time here? ", link("Create an account", "signup", () => ({ email: emailIn.value }))),
      h("p", { class: "fine" }, "Forgot your password? ", link("Reset it on this computer", "reset", () => ({ email: emailIn.value })),
        ". Don't tick \"keep me signed in\" on a shared computer."));
  }

  function signUpCard({ email = "", notice = "" } = {}) {
    const error = h("p", { class: "form-error", role: "alert" });
    const name = h("input", { id: "f-name", name: "name", autocomplete: "name", required: true });
    const emailIn = h("input", { id: "f-email", name: "email", type: "email", autocomplete: "email", autocapitalize: "none", spellcheck: "false", required: true, value: email });
    const cohort = h("select", { id: "f-cohort", name: "cohort", required: true },
      h("option", { value: "" }, "Choose a semester"),
      cohortOptions(config).map((o) => h("option", { value: o.value }, o.label)));
    const pass = h("input", { id: "f-pass", name: "password", type: "password", autocomplete: "new-password", required: true, minlength: String(MIN_PASSWORD) });
    const pass2 = h("input", { id: "f-pass2", name: "confirm", type: "password", autocomplete: "new-password", required: true });
    const keep = h("input", { id: "f-keep", type: "checkbox" });
    const go = h("button", { class: "btn primary big", type: "submit" }, "Create account");
    const setBusy = busy(go, "Create account", "Creating...");

    const submit = async (event) => {
      event.preventDefault();
      error.textContent = "";
      setBusy(true);
      try {
        const profile = await accounts.create({ name: name.value, email: emailIn.value, cohort: cohort.value, password: pass.value, confirm: pass2.value });
        setBusy(false);
        return onSignedIn(profile, keep.checked);
      } catch (err) {
        setBusy(false);
        error.textContent = err instanceof AccountError ? err.message : "This browser can't create the account. Try an up-to-date Chrome, Edge, Safari or Firefox.";
        const field = { name, email: emailIn, cohort, password: pass, confirm: pass2 }[err && err.code];
        if (field) field.focus();
        if (err && (err.code === "password" || err.code === "confirm")) { pass.value = ""; pass2.value = ""; }
      }
    };

    return h("section", { class: "login-card" },
      h("h2", null, "Create your account"),
      notice && h("div", { class: "notice", role: "status" }, notice),
      h("p", { class: "fine" }, `Your account and test history stay in this browser. Nothing is sent anywhere until you email your results to ${who}.`),
      h("form", { class: "form", onsubmit: submit, novalidate: true },
        h("label", { for: "f-name" }, "Full name"), name,
        h("label", { for: "f-email" }, "Utah email"), emailIn,
        h("p", { class: "fine" }, `Use the address you'll send your results from. ${who} matches your tests to you by this address, so type it carefully.`),
        h("label", { for: "f-cohort" }, "Semester you started at U-CREW"), cohort,
        h("label", { for: "f-pass" }, "Password"), pass,
        h("p", { class: "fine" }, `At least ${MIN_PASSWORD} characters. Nobody can look it up. If you forget it, you can reset it, which clears the history saved on this computer.`),
        h("label", { for: "f-pass2" }, "Type the password again"), pass2,
        h("label", { class: "check", for: "f-keep" }, keep, " Keep me signed in on this computer"),
        error,
        h("div", { class: "actions" }, go)),
      h("p", { class: "fine" }, "Already have an account? ", link("Sign in", "signin", () => ({ email: emailIn.value }))));
  }

  function resetCard({ email = "" } = {}) {
    const error = h("p", { class: "form-error", role: "alert" });
    const emailIn = h("input", { id: "f-email", name: "email", type: "email", autocomplete: "username", autocapitalize: "none", spellcheck: "false", required: true, value: email });
    const confirmBox = h("div", { class: "confirm-box" });
    const go = h("button", { class: "btn primary big", type: "submit" }, "Continue");

    const submit = async (event) => {
      event.preventDefault();
      error.textContent = "";
      confirmBox.replaceChildren();
      const account = await accounts.find(emailIn.value);
      if (!account) {
        error.textContent = "There's no account for that email on this computer. Create one instead.";
        return;
      }
      const mine = createStorage(undefined, account.sid);
      const attempts = mine.getAttempts();
      const unsent = attempts.filter((a) => !a.sentAt).length;
      const lost = attempts.length
        ? `This deletes the account and ${plural(attempts.length, "test")} saved in this browser${unsent ? `, including ${plural(unsent, "test")} you haven't emailed yet. Those can't be recovered` : ""}.`
        : "This deletes the account from this browser. No tests are saved on it.";
      confirmBox.append(
        h("div", { class: "notice", role: "status" }, lost),
        h("p", { class: "fine" }, `You'll create the account again with a new password. ${who} can send you a file that restores tests he has already received.`),
        h("div", { class: "actions" },
          h("button", { class: "btn primary", type: "button", onclick: async () => {
            mine.wipe();
            await accounts.remove(account.email);
            show("signup", { email: account.email, notice: "Account deleted from this browser. Create it again with a new password." });
          } }, "Delete and start over"),
          h("button", { class: "btn", type: "button", onclick: () => confirmBox.replaceChildren() }, "Cancel")));
    };

    return h("section", { class: "login-card" },
      h("h2", null, "Reset your account on this computer"),
      h("p", { class: "fine" }, "Passwords are stored only in this browser, so nobody can look yours up or change it for you. Resetting deletes the account and the history saved here, then you create it again."),
      h("form", { class: "form", onsubmit: submit, novalidate: true },
        h("label", { for: "f-email" }, "Email"), emailIn,
        error,
        h("div", { class: "actions" }, go)),
      confirmBox,
      h("p", { class: "fine" }, link("Back to sign in", "signin", () => ({ email: emailIn.value }))));
  }

  show("signin");
}
