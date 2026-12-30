/* Lazy, read-only overview independent of the main SU listing. */
(function () {
  "use strict";

  document.addEventListener("DOMContentLoaded", () => {
    const modal = document.getElementById("suAttributesModal");
    if (!modal) return;
    const table = document.getElementById("suAttributesTable");
    const body = document.getElementById("suAttributesTableBody");
    const noMatches = document.getElementById("suAttributesNoMatches");
    const content = document.getElementById("suAttributesContent");
    const loading = document.getElementById("suAttributesLoading");
    const error = document.getElementById("suAttributesError");
    const columns = Array.from(table.querySelectorAll("th[data-column]"), header => header.dataset.column);
    const termFields = new Set([
      "sj_typ", "deposit_typ", "boundary_visibility", "deposit_removed", "negativ_typ",
      "shape_plan", "shape_sides", "shape_bottom", "structure_typ", "construction_typ", "binder", "basic_material"
    ]);
    const i18n = window.ArcheoI18n;
    let loaded = false;
    let pending = false;

    async function load() {
      if (loaded || pending) return;
      pending = true;
      loading.hidden = false;
      error.hidden = true;
      modal.setAttribute("aria-busy", "true");
      try {
        const response = await fetch(modal.dataset.attributesUrl, {
          headers: { Accept: "application/json" }, credentials: "same-origin"
        });
        if (!response.ok || response.redirected) throw new Error(i18n.t("su.attributes_error"));
        const data = await response.json();
        if (!Array.isArray(data.rows)) throw new Error(i18n.t("su.attributes_error"));
        const fragment = document.createDocumentFragment();
        data.rows.forEach(record => {
          const row = document.createElement("tr");
          row.dataset.listRow = "";
          columns.forEach(key => {
            const value = record[key];
            const raw = value == null ? "" : typeof value === "boolean" ? (value ? "yes" : "no") : String(value);
            let text = raw;
            if (typeof value === "boolean") {
              text = i18n.t(value ? "common.yes" : "common.no");
            } else if (termFields.has(key) || key === "color") {
              text = i18n.term(key === "color" ? "deposit_color" : key, value);
            }
            const cell = document.createElement("td");
            cell.dataset.sortValue = text;
            cell.dataset.searchValue = text === raw ? text : `${raw} ${text}`;
            cell.textContent = text || "\u2014";
            row.appendChild(cell);
          });
          fragment.appendChild(row);
        });
        noMatches.cells[0].textContent = i18n.t(data.rows.length ? "su.no_matches" : "su.no_records");
        body.replaceChildren(fragment, noMatches);
        window.ArcheoDBInitListTable("suAttributes");
        loaded = true;
        content.hidden = false;
      } catch (_error) {
        error.querySelector("[data-attributes-error]").textContent = i18n.t("su.attributes_error");
        error.hidden = false;
      } finally {
        pending = false;
        loading.hidden = true;
        modal.removeAttribute("aria-busy");
      }
    }

    modal.addEventListener("show.bs.modal", load);
    error.querySelector("[data-attributes-retry]").addEventListener("click", load);
  });
})();
