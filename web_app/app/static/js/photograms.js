(function () {
  "use strict";

  function qs(sel, root = document) { return root.querySelector(sel); }
  function qsa(sel, root = document) { return Array.from(root.querySelectorAll(sel)); }

  // ---------------------------
  // SearchSelect component (same idea as in photos.js)
  // data-mode="single|multi"
  // data-endpoint="..."
  // data-hidden-name="..."
  // ---------------------------
  const debounce = (fn, ms) => {
    let t = null;
    return (...args) => {
      clearTimeout(t);
      t = setTimeout(() => fn(...args), ms);
    };
  };

  const el = (html) => {
    const t = document.createElement("template");
    t.innerHTML = html.trim();
    return t.content.firstChild;
  };

  function initSearchSelect(container) {
    if (!container || container._searchSelect) return;

    const mode = container.dataset.mode || "multi";
    const endpoint = container.dataset.endpoint;
    const hiddenName = container.dataset.hiddenName;
    const placeholder = container.dataset.placeholder || window.ArcheoI18n.t('common.search');

    if (!endpoint || !hiddenName) return;

    container.classList.add("position-relative");

    // IMPORTANT: preserve any prefilled hidden inputs already inside container
    const prefilled = qsa(`input[type="hidden"][name="${hiddenName}"]`, container)
      .map((x) => x.value);

    // If component is re-init, don't duplicate old DOM
    container.innerHTML = "";

    const input = el(`<input type="text" class="form-control" placeholder="${placeholder}">`);
    const dropdown = el(`<div class="list-group position-absolute w-100 shadow-sm" style="z-index: 50; display:none; max-height:220px; overflow:auto;"></div>`);
    const chips = el(`<div class="mt-2 d-flex flex-wrap gap-1"></div>`);

    container.appendChild(input);
    container.appendChild(dropdown);
    container.appendChild(chips);

    const clearDropdown = () => {
      dropdown.style.display = "none";
      dropdown.innerHTML = "";
    };

    const removeHiddenByValue = (val) => {
      qsa(`input[type="hidden"][name="${hiddenName}"]`, container)
        .filter((n) => n.value === String(val))
        .forEach((n) => n.remove());
    };

    const addHidden = (val) => {
      const hidden = el(`<input type="hidden" name="${hiddenName}">`);
      hidden.value = String(val);
      container.appendChild(hidden);
      return hidden;
    };

    const addChip = (id, text) => {
      const sid = String(id);

      if (mode === "single") {
        chips.innerHTML = "";
        qsa(`input[type="hidden"][name="${hiddenName}"]`, container).forEach(n => n.remove());
      } else {
        // prevent duplicates
        const exists = qsa(`input[type="hidden"][name="${hiddenName}"]`, container)
          .some(n => n.value === sid);
        if (exists) return;
      }

      const chip = el(`
        <span class="badge text-bg-secondary d-inline-flex align-items-center gap-2">
          <span class="chip-text"></span>
          <button type="button" class="btn btn-sm btn-light py-0 px-1">x</button>
        </span>
      `);
      chip.querySelector(".chip-text").textContent = text || sid;

      const hidden = addHidden(sid);

      chip.querySelector("button").addEventListener("click", () => {
        hidden.remove();
        chip.remove();
      });

      chips.appendChild(chip);
    };

    const fetchItems = debounce(async () => {
      const q = input.value.trim();
      if (!q) {
        clearDropdown();
        return;
      }
      try {
        const url = new URL(endpoint, window.location.origin);
        url.searchParams.set("q", q);
        url.searchParams.set("limit", "20");
        url.searchParams.set("page", "1");

        const resp = await fetch(url.toString(), { credentials: "same-origin" });
        if (!resp.ok) throw new Error(window.ArcheoI18n.t('su.link_search_failed'));
        const data = await resp.json();
        const results = data.results || [];

        dropdown.innerHTML = "";
        results.forEach(item => {
          const a = el(`<button type="button" class="list-group-item list-group-item-action"></button>`);
          a.textContent = item.text;
          a.addEventListener("click", () => {
            addChip(item.id, item.text);
            input.value = "";
            clearDropdown();
          });
          dropdown.appendChild(a);
        });

        dropdown.style.display = results.length ? "block" : "none";
      } catch (e) {
        clearDropdown();
      }
    }, 250);

    input.addEventListener("input", fetchItems);

    // close dropdown on outside click
    document.addEventListener("click", (ev) => {
      if (!container.contains(ev.target)) clearDropdown();
    });

    // expose API
    container._searchSelect = {
      setSingle(id, text) { addChip(id, text); },
      setMulti(values) { (values || []).forEach(v => addChip(v.id, v.text)); },
      clear() {
        chips.innerHTML = "";
        qsa(`input[type="hidden"][name="${hiddenName}"]`, container).forEach(n => n.remove());
      },
      // for prefilled-only values (no text) -> show value as chip text
      setFromHiddenExisting() {
        this.clear();
        const vals = prefilled.map(v => ({ id: v, text: v }));
        this.setMulti(vals);
        if (mode === "single" && vals.length) {
          this.clear();
          this.setSingle(vals[0].id, vals[0].text);
        }
      }
    };

    // render prefilled values (filters etc.)
    if (prefilled.length) {
      container._searchSelect.setFromHiddenExisting();
    } else if (mode === "single" && container.dataset.initialValue) {
      container._searchSelect.setSingle(container.dataset.initialValue, container.dataset.initialValue);
    }
  }

  function initAllSearchSelect(root = document) {
    qsa(".search-select", root).forEach(initSearchSelect);
  }

  // ---------------------------
  // Bootstrap modal helper
  // ---------------------------
  function safeGetBootstrapModal(el) {
    if (!el || typeof bootstrap === "undefined" || !bootstrap.Modal) return null;
    return bootstrap.Modal.getOrCreateInstance(el);
  }

  // ---------------------------
  // Edit / Delete modals
  // ---------------------------
  const navigation = window.ArcheoEntityNavigation?.register("modalEdit", "photogram", openEdit);
  let editLoadVersion = 0;
  qs("#modalEdit")?.addEventListener("hidden.bs.modal", () => { editLoadVersion++; });
  async function openEdit(id) {
    const version = ++editLoadVersion;
    const modalEl = qs("#modalEdit");
    const form = qs("#editForm");
    const editIdEl = qs("#editId");
    const typSel = qs("#editTyp");
    const datumInp = qs("#editDatum");
    const notesInp = qs("#editNotes");

    if (!modalEl || !form) return;

    const modal = safeGetBootstrapModal(modalEl);
    if (!modal) return;

    const apiTmpl = (window.PHOTOGRAMS && window.PHOTOGRAMS.apiDetailTmpl) || "";
    const editTmpl = (window.PHOTOGRAMS && window.PHOTOGRAMS.editActionTmpl) || "";
    if (!apiTmpl || !editTmpl) return;

    const apiUrl = apiTmpl.replace("__ID__", encodeURIComponent(id));
    const editAction = editTmpl.replace("__ID__", encodeURIComponent(id));

    // IMPORTANT: SearchSelect inside modal must be initialized
    initAllSearchSelect(form);

    const resp = await fetch(apiUrl, { headers: { "Accept": "application/json" } });
    if (!resp.ok) {
      throw new Error(window.ArcheoI18n.t('media.failed_to_load_photogram'));
    }
    const data = await resp.json();
    if (version !== editLoadVersion) return;
    form.action = editAction;
    if (editIdEl) editIdEl.textContent = id;

    if (typSel && data.photogram_typ) typSel.value = data.photogram_typ;
    if (datumInp) datumInp.value = data.datum || "";
    if (notesInp) notesInp.value = data.notes || "";

    // --- Fill modal SearchSelect UI (NOT just hidden inputs) ---
    const setSingle = (hiddenName, value) => {
      const ss = qs(`.search-select[data-hidden-name="${hiddenName}"]`, form);
      if (!ss || !ss._searchSelect) return;
      ss._searchSelect.clear();
      if (value) ss._searchSelect.setSingle(value, value);
    };

    const setMulti = (hiddenName, arr, prefix = "") => {
      const ss = qs(`.search-select[data-hidden-name="${hiddenName}"]`, form);
      if (!ss || !ss._searchSelect) return;
      ss._searchSelect.clear();
      (arr || []).forEach(v => {
        const txt = prefix ? `${prefix} ${v}` : String(v);
        ss._searchSelect.setMulti([{ id: String(v), text: txt }]);
      });
    };

    setSingle("author", data.author || "");
    setSingle("ref_sketch", data.ref_sketch || "");
    setSingle("ref_photo_from", data.ref_photo_from || "");
    setSingle("ref_photo_to", data.ref_photo_to || "");

    const links = data.links || {};
    setMulti("ref_sj", links.sj_ids || [], window.ArcheoI18n.t('common.su'));
    setMulti("ref_polygon", links.polygon_names || [], "");
    setMulti("ref_section", links.section_ids || [], window.ArcheoI18n.t('field.section.id'));

    modal.show();
    navigation?.setCurrent(id);
  }

  function openDelete(id) {
    const modalEl = qs("#modalDelete");
    const form = qs("#deleteForm");
    const idEl = qs("#deleteId");
    if (!modalEl || !form) return;

    const modal = safeGetBootstrapModal(modalEl);
    if (!modal) return;

    const delTmpl = (window.PHOTOGRAMS && window.PHOTOGRAMS.deleteActionTmpl) || "";
    if (!delTmpl) return;

    form.action = delTmpl.replace("__ID__", encodeURIComponent(id));
    if (idEl) idEl.textContent = id;

    modal.show();
  }

  // ---------------------------
  // Bulk selection wiring
  // ---------------------------
  function wireBulkSelection() {
    const bulkForm = qs("#bulkForm");
    const bulkSelectedContainer = qs("#bulkSelectedContainer");
    if (!bulkForm || !bulkSelectedContainer) return;

    const renderBulkSelected = () => {
      bulkSelectedContainer.innerHTML = "";
      qsa(".photogram-check:checked").forEach(chk => {
        bulkSelectedContainer.appendChild(el(`<input type="hidden" name="photogram_ids" value="${chk.value}">`));
      });
    };

    qsa(".photogram-check").forEach(chk => {
      chk.addEventListener("change", renderBulkSelected);
    });

    const btnSelectAll = qs("#btnSelectAll");
    const btnClear = qs("#btnClearSelection");
    if (btnSelectAll) btnSelectAll.addEventListener("click", () => {
      qsa(".photogram-check").forEach(chk => chk.checked = true);
      renderBulkSelected();
    });
    if (btnClear) btnClear.addEventListener("click", () => {
      qsa(".photogram-check").forEach(chk => chk.checked = false);
      renderBulkSelected();
    });

    bulkForm.addEventListener("submit", (ev) => {
      renderBulkSelected();
      const action = qs('[name="action"]', bulkForm)?.value || "";
      if (action === "delete" && !window.confirm(window.ArcheoI18n.t('media.delete_selected_photograms_this_cannot_be_undone'))) {
        ev.preventDefault();
      }
    });
  }

  // ---------------------------
  // Gallery buttons
  // ---------------------------
  function wireGalleryButtons() {
    document.addEventListener("click", (e) => {
      const editBtn = e.target.closest(".btnEdit");
      const delBtn = e.target.closest(".btnDelete");

      if (editBtn) {
        const id = editBtn.getAttribute("data-id");
        if (id) openEdit(id).catch((err) => console.error(err));
      }

      if (delBtn) {
        const id = delBtn.getAttribute("data-id");
        if (id) openDelete(id);
      }
    });
  }

  document.addEventListener("DOMContentLoaded", () => {
    // THIS was missing -> without it SearchSelect never appears
    initAllSearchSelect(document);

    wireBulkSelection();
    wireGalleryButtons();

    const requestedPhotogram = new URLSearchParams(window.location.search).get("edit_photogram");
    if (requestedPhotogram) {
      openEdit(requestedPhotogram).catch((err) => console.error(err));
    }
  });
})();
