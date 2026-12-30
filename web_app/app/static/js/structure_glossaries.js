(function () {
  "use strict";
  const t = (key, fallback, params = {}) => window.ArcheoI18n?.t(key, params) ?? fallback;

  document.addEventListener("DOMContentLoaded", () => {
    const modal = document.getElementById("structureGlossaryModal");
    if (!modal) return;
    const endpoint = window.ArcheoSuEditorConfig.structureGlossariesUrl;
    const selects = [...document.querySelectorAll("select[data-structure-glossary]")];
    const form = document.getElementById("structureGlossaryForm");
    const input = document.getElementById("structureGlossaryValue");
    const error = document.getElementById("structureGlossaryError");
    const choices = {};
    let pending, loaded = false, saving = false, target, parent, opener;

    function render(select, value = select.value) {
      const values = [...(choices[select.dataset.structureGlossary] || [])];
      // Older clients and inactive dictionary entries must not erase saved text.
      if (value && !values.includes(value)) values.push(value);
      select.replaceChildren(new Option(window.ArcheoI18n.t("common.choose"), ""));
      values.forEach(item => select.add(new Option(window.ArcheoI18n.term(select.dataset.structureGlossary, item), item)));
      select.value = value || "";
    }
    window.ArcheoStructureGlossaries = { setValue: (select, value) => render(select, value ?? "") };

    function status(message) {
      document.querySelectorAll("[data-glossary-status]").forEach(node => { node.textContent = message; });
    }

    async function jsonRequest(options = {}) {
      const controller = new AbortController();
      const timeout = setTimeout(() => controller.abort(), 15000);
      try {
        const response = await fetch(endpoint, { credentials: "same-origin", signal: controller.signal,
          ...options, headers: { Accept: "application/json", ...options.headers } });
        const data = await response.json();
        if (!response.ok) throw new Error(data.error || t("glossary.access_failed", "Unable to access the glossary."));
        return data;
      } finally {
        clearTimeout(timeout);
      }
    }

    function load() {
      if (loaded) return Promise.resolve();
      if (pending) return pending;
      pending = jsonRequest().then(data => {
        if (!data.choices || selects.some(select => !Array.isArray(data.choices[select.dataset.structureGlossary]))) {
          throw new Error(t("glossary.invalid_response", "Invalid glossary response."));
        }
        Object.entries(data.choices).forEach(([field, values]) => { choices[field] = values; });
        selects.forEach(select => render(select));
        loaded = true;
        status("");
      }).catch(() => {
        status(t("glossary.load_failed", "Unable to load values. Select the field to retry."));
      }).finally(() => { pending = null; });
      return pending;
    }

    selects.forEach(select => select.addEventListener("focus", load));
    document.getElementById("editSuModal")?.addEventListener("show.bs.modal", load);
    if (selects.some(select => !select.closest(".modal"))) load();

    document.querySelectorAll("[data-define-structure]").forEach(button => {
      button.addEventListener("click", () => {
        opener = button;
        target = document.getElementById(button.dataset.defineStructure);
        parent = button.closest(".modal");
        const label = button.dataset.glossaryLabel.toLowerCase();
        document.getElementById("structureGlossaryTitle").textContent = t("glossary.define_named", `Define ${label}`, {label});
        document.getElementById("structureGlossaryLabel").textContent = button.dataset.glossaryLabel;
        input.maxLength = Number(button.dataset.glossaryLimit);
        input.value = "";
        error.hidden = true;
        const show = () => bootstrap.Modal.getOrCreateInstance(modal).show();
        // Bootstrap supports one active modal; keep the unsaved SU form intact.
        if (parent) {
          parent.addEventListener("hidden.bs.modal", show, { once: true });
          bootstrap.Modal.getOrCreateInstance(parent).hide();
        } else show();
      });
    });
    modal.addEventListener("shown.bs.modal", () => input.focus());
    modal.addEventListener("hide.bs.modal", event => { if (saving) event.preventDefault(); });
    modal.addEventListener("hidden.bs.modal", () => {
      if (parent) {
        parent.addEventListener("shown.bs.modal", () => opener?.focus(), { once: true });
        bootstrap.Modal.getOrCreateInstance(parent).show();
      } else opener?.focus();
    });

    form.addEventListener("submit", async event => {
      event.preventDefault();
      if (saving || !target || !form.reportValidity()) return;
      const value = input.value.trim();
      if (!value) {
        error.textContent = t("glossary.enter_value", "Enter a glossary value.");
        error.hidden = false;
        return;
      }
      saving = true;
      error.hidden = true;
      form.querySelectorAll("button, input").forEach(control => { control.disabled = true; });
      try {
        await load();
        const field = target.dataset.structureGlossary;
        const data = await jsonRequest({ method: "POST",
          headers: { "Content-Type": "application/json",
            "X-CSRFToken": document.querySelector('meta[name="csrf-token"]')?.content || "" },
          body: JSON.stringify({ field, value }) });
        if (data.field !== field || typeof data.value !== "string") throw new Error(t("glossary.invalid_response", "Invalid glossary response."));
        const values = choices[field] ||= [];
        if (!values.includes(data.value)) values.push(data.value);
        selects.filter(select => select.dataset.structureGlossary === field).forEach(select => render(select));
        target.value = data.value;
        target.dispatchEvent(new Event("change", { bubbles: true }));
        saving = false;
        bootstrap.Modal.getOrCreateInstance(modal).hide();
      } catch (failure) {
        error.textContent = failure.name === "AbortError" ? t("glossary.timeout", "Request timed out. Try again.") : failure.message;
        error.hidden = false;
      } finally {
        saving = false;
        form.querySelectorAll("button, input").forEach(control => { control.disabled = false; });
      }
    });
  });
})();
