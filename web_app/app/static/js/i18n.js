(function () {
  "use strict";
  const catalogs = window.ArcheoI18nCatalogs || {};
  const messages = catalogs.interface || {};
  const terminology = catalogs.terminology || {};

  window.ArcheoI18n = {
    t(key, params = {}) {
      const text = Object.hasOwn(messages, key) ? messages[key] : key;
      return text.replace(/\{(\w+)\}/g, (match, name) =>
        Object.hasOwn(params, name) ? String(params[name]) : match);
    },
    html(key, params = {}) {
      return this.t(key, params).replace(/[&<>"']/g, char => ({
        "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
      })[char]);
    },
    term(domain, value) {
      if (value == null) return "";
      const key = `${domain}.${value}`;
      return Object.hasOwn(terminology, key) ? terminology[key] : String(value);
    }
  };

  // Some legacy attributes also permit project-specific free text.
  document.addEventListener("DOMContentLoaded", () => {
    document.querySelectorAll("[data-term-preview-for]").forEach(preview => {
      const input = document.getElementById(preview.dataset.termPreviewFor);
      if (!input) return;
      function update() {
        const label = window.ArcheoI18n.term(preview.dataset.termDomain, input.value);
        preview.textContent = label;
        preview.hidden = !label || label === input.value;
      }
      input.addEventListener("input", update);
      input.addEventListener("change", update);
      update();
    });
  });
})();
