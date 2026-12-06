import { h, mount } from "../ui/dom.js";

export function renderSetup(ctx) {
  const { config, storage, root, navigate } = ctx;
  const existing = storage.getProfile();
  const domain = config.email_domain;
  const error = h("p", { class: "form-error", role: "alert" });

  const name = h("input", { id: "f-name", name: "name", autocomplete: "name", required: true, value: existing?.name || "" });
  const email = h("input", {
    id: "f-email", name: "email", type: "email", autocomplete: "email", required: true,
    placeholder: domain ? `you@${domain}` : "you@example.com", value: existing?.email || "",
  });
  const cohort = h(
    "select", { id: "f-cohort", name: "cohort", required: true },
    h("option", { value: "" }, "Choose one"),
    config.cohorts.map((c) => h("option", { value: c, selected: existing?.cohort === c }, c)),
  );

  const submit = (event) => {
    event.preventDefault();
    const profile = { name: name.value.trim(), email: email.value.trim().toLowerCase(), cohort: cohort.value };
    if (profile.name.length < 2) return void (error.textContent = "Enter your full name.");
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(profile.email)) return void (error.textContent = "Enter a valid email address.");
    if (domain && !(profile.email.endsWith("@" + domain) || profile.email.endsWith("." + domain))) {
      return void (error.textContent = `Use your @${domain} email so your results match your history.`);
    }
    if (!profile.cohort) return void (error.textContent = "Choose the semester you started at U-CREW.");
    storage.saveProfile(profile);
    navigate("#/home");
  };

  const restore = h("input", { type: "file", accept: "application/json,.json", class: "visually-hidden", id: "f-restore",
    onchange: async (e) => {
      const file = e.target.files[0];
      if (!file) return;
      try {
        const added = storage.restore(JSON.parse(await file.text()));
        if (storage.getProfile()) navigate("#/home");
        else error.textContent = `Restored ${added} test(s). Fill in your details to continue.`;
      } catch (err) {
        error.textContent = err.message;
      }
    } });

  mount(root,
    h("section", { class: "narrow" },
      h("h1", null, existing ? "Edit your details" : "Before you start"),
      h("p", { class: "lede" }, "These identify your results when you email them to U-CREW. They stay in this browser until you send them."),
      h("form", { class: "form", onsubmit: submit, novalidate: true },
        h("label", { for: "f-name" }, "Full name"), name,
        h("label", { for: "f-email" }, "University email"), email,
        h("label", { for: "f-cohort" }, "Semester you started at U-CREW"), cohort,
        error,
        h("div", { class: "actions" },
          h("button", { class: "btn primary", type: "submit" }, existing ? "Save details" : "Continue"),
          existing && h("a", { class: "btn quiet", href: "#/home" }, "Cancel"),
        ),
      ),
      !existing && h("p", { class: "fine" },
        "Taken this on another computer? ",
        h("label", { class: "linklike", for: "f-restore" }, "Restore a history backup"), restore),
    ),
  );
  name.focus();
}
