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
        if (!response.ok || response.redirected) throw new Error("Unable to load SU attributes.");
        const data = await response.json();
        if (!Array.isArray(data.rows)) throw new Error("Unable to load SU attributes.");
        const fragment = document.createDocumentFragment();
        data.rows.forEach(record => {
          const row = document.createElement("tr");
          row.dataset.listRow = "";
          columns.forEach(key => {
            const value = record[key];
            const text = value == null ? "" : typeof value === "boolean" ? (value ? "yes" : "no") : String(value);
            const cell = document.createElement("td");
            cell.dataset.searchValue = text;
            cell.textContent = text || "\u2014";
            row.appendChild(cell);
          });
          fragment.appendChild(row);
        });
        noMatches.cells[0].textContent = data.rows.length ? "No SUs match the filters." : "No SUs stored yet.";
        body.replaceChildren(fragment, noMatches);
        window.ArcheoDBInitListTable("suAttributes");
        loaded = true;
        content.hidden = false;
      } catch (_error) {
        error.querySelector("[data-attributes-error]").textContent = "Unable to load SU attributes.";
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
