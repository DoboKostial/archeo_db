// static/js/sketches.js
(function () {
  // ---------------------------
  // small helpers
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

  const q = (root, sel) => (root ? root.querySelector(sel) : null);

  const setVal = (root, sel, value) => {
    const n = q(root, sel);
    if (n) n.value = value ?? "";
  };

  // ---------------------------
  // SearchSelect component
  // ---------------------------
  function initSearchSelect(container) {
    const mode = container.dataset.mode || "multi";
    const endpoint = container.dataset.endpoint;
    const hiddenName = container.dataset.hiddenName;
    const placeholder = container.dataset.placeholder || window.ArcheoI18n.t('common.search');

    container.classList.add("position-relative");

    const input = el(`<input type="text" class="form-control" placeholder="${placeholder}">`);
    const dropdown = el(
      `<div class="list-group position-absolute w-100 shadow-sm" style="z-index: 50; display:none; max-height:220px; overflow:auto;"></div>`
    );
    const chips = el(`<div class="mt-2 d-flex flex-wrap gap-1"></div>`);

    container.appendChild(input);
    container.appendChild(dropdown);
    container.appendChild(chips);

    const clearDropdown = () => {
      dropdown.style.display = "none";
      dropdown.innerHTML = "";
    };

    const addChip = (id, text) => {
      if (mode === "single") {
        chips.innerHTML = "";
        [...container.querySelectorAll(`input[type="hidden"][name="${hiddenName}"]`)].forEach(n => n.remove());
      } else {
        const exists = [...container.querySelectorAll(`input[type="hidden"][name="${hiddenName}"]`)]
          .some(n => n.value === String(id));
        if (exists) return;
      }

      const chip = el(`
        <span class="badge text-bg-secondary d-inline-flex align-items-center gap-2">
          <span class="chip-text"></span>
          <button type="button" class="btn btn-sm btn-light py-0 px-1">x</button>
        </span>
      `);
      chip.querySelector(".chip-text").textContent = text;

      const hidden = el(`<input type="hidden" name="${hiddenName}">`);
      hidden.value = id;

      chip.querySelector("button").addEventListener("click", () => {
        hidden.remove();
        chip.remove();
      });

      chips.appendChild(chip);
      container.appendChild(hidden);
    };

    const fetchItems = debounce(async () => {
      const qq = input.value.trim();
      if (!qq) {
        clearDropdown();
        return;
      }
      try {
        const url = new URL(endpoint, window.location.origin);
        url.searchParams.set("q", qq);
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

    document.addEventListener("click", (ev) => {
      if (!container.contains(ev.target)) clearDropdown();
    });

    container._searchSelect = {
      setSingle(id, text) { addChip(id, text); },
      setMulti(values) { values.forEach(v => addChip(v.id, v.text)); },
      clear() {
        chips.innerHTML = "";
        [...container.querySelectorAll(`input[type="hidden"][name="${hiddenName}"]`)].forEach(n => n.remove());
      }
    };

    if (mode === "single" && container.dataset.initialValue) {
      container._searchSelect.setSingle(container.dataset.initialValue, container.dataset.initialValue);
    }
  }

  function initAllSearchSelect(root = document) {
    root.querySelectorAll(".search-select").forEach(initSearchSelect);
  }

  initAllSearchSelect(document);


  
  function prefillSearchSelects(root = document) {
  const inputs = [...root.querySelectorAll("input.prefill[data-target]")];
  if (!inputs.length) return;

  const grouped = new Map(); // name -> [values]
  inputs.forEach(inp => {
    const name = inp.dataset.target;
    const id = String(inp.value);
    if (!grouped.has(name)) grouped.set(name, []);
    grouped.get(name).push(id);
  });

  grouped.forEach((ids, name) => {
    const ss = root.querySelector(`.search-select[data-hidden-name="${name}"]`);
    if (!ss || !ss._searchSelect) return;

    ss._searchSelect.clear();

    const mode = ss.dataset.mode || "multi";
    if (mode === "single") {
      const v = ids[0];
      ss._searchSelect.setSingle(v, v);
    } else {
      const values = ids.map(v => {
        const text =
          (name === "ref_sj") ? window.ArcheoI18n.t('common.su_number', {arg1: v}) :
          (name === "ref_section") ? window.ArcheoI18n.t('media.section_arg1', {arg1: v}) :
          String(v);
        return { id: v, text };
      });
      ss._searchSelect.setMulti(values);
    }
  });
}

document.querySelectorAll("form").forEach(form => prefillSearchSelects(form));


  // ---------------------------
  // Bulk selection wiring
  // ---------------------------
  const bulkForm = document.getElementById("bulkForm");
  const bulkSelectedContainer = document.getElementById("bulkSelectedContainer");

  const checkboxSelector = ".sketch-check, .photo-check, .item-check";
  const hiddenInputName = "sketch_ids"; // adjust in template/backend if needed

  function renderBulkSelected() {
    if (!bulkSelectedContainer) return;
    bulkSelectedContainer.innerHTML = "";
    document.querySelectorAll(`${checkboxSelector}:checked`).forEach(chk => {
      bulkSelectedContainer.appendChild(el(`<input type="hidden" name="${hiddenInputName}" value="${chk.value}">`));
    });
  }

  document.querySelectorAll(checkboxSelector).forEach(chk => {
    chk.addEventListener("change", renderBulkSelected);
  });

  const btnSelectAll = document.getElementById("btnSelectAll");
  const btnClear = document.getElementById("btnClearSelection");

  if (btnSelectAll) btnSelectAll.addEventListener("click", () => {
    document.querySelectorAll(checkboxSelector).forEach(chk => chk.checked = true);
    renderBulkSelected();
  });
  if (btnClear) btnClear.addEventListener("click", () => {
    document.querySelectorAll(checkboxSelector).forEach(chk => chk.checked = false);
    renderBulkSelected();
  });

  if (bulkForm) bulkForm.addEventListener("submit", (ev) => {
    renderBulkSelected();
    const action = bulkForm.querySelector('[name="action"]')?.value || "";
    if (action === "delete" && !window.confirm(window.ArcheoI18n.t('media.delete_selected_sketches_this_cannot_be_undone'))) {
      ev.preventDefault();
    }
  });

  // ---------------------------
  // Edit / Delete modals
  // ---------------------------
  const modalEditEl = document.getElementById("modalEdit");
  const modalDeleteEl = document.getElementById("modalDelete");
  const editForm = document.getElementById("editForm");
  const deleteForm = document.getElementById("deleteForm");
  const editId = document.getElementById("editIdSketch") || document.getElementById("editId");
  const deleteId = document.getElementById("deleteIdSketch") || document.getElementById("deleteId");

  const bsEdit = modalEditEl ? new bootstrap.Modal(modalEditEl) : null;
  const bsDelete = modalDeleteEl ? new bootstrap.Modal(modalDeleteEl) : null;
  const navigation = window.ArcheoEntityNavigation?.register("modalEdit", "sketch", openEdit);
  let editLoadVersion = 0;
  modalEditEl?.addEventListener("hidden.bs.modal", () => { editLoadVersion++; });

  const ssGet = (root, hiddenName) =>
    root ? root.querySelector(`.search-select[data-hidden-name="${hiddenName}"]`) : null;

  const ssSetSingle = (root, hiddenName, id, text) => {
    const ss = ssGet(root, hiddenName);
    if (!ss || !ss._searchSelect) return;
    ss._searchSelect.clear();
    if (id !== null && id !== undefined && String(id) !== "") {
      ss._searchSelect.setSingle(String(id), text ?? String(id));
    }
  };

  const ssSetMulti = (root, hiddenName, values, labelPrefix = "") => {
    const ss = ssGet(root, hiddenName);
    if (!ss || !ss._searchSelect) return;
    ss._searchSelect.clear();
    const vv = Array.isArray(values) ? values : [];
    ss._searchSelect.setMulti(
      vv.map(v => ({
        id: String(v),
        text: labelPrefix ? `${labelPrefix} ${v}` : String(v),
      }))
    );
  };

  async function openEdit(idSketch) {
    const version = ++editLoadVersion;
    const url = `/sketches/api/detail/${encodeURIComponent(idSketch)}`;
    const resp = await fetch(url, { credentials: "same-origin" });
    if (!resp.ok) throw new Error(window.ArcheoI18n.t('media.failed_to_load_sketch'));
    const data = await resp.json();
    if (version !== editLoadVersion) return;

    if (editId) editId.textContent = data.id_sketch;
    if (editForm) editForm.action = `/sketches/edit/${encodeURIComponent(data.id_sketch)}`;

    // basic fields
    setVal(editForm, 'select[name="sketch_typ"]', data.sketch_typ);
    setVal(editForm, 'input[name="datum"]', data.datum || "");
    setVal(editForm, 'input[name="notes"]', data.notes || "");

    // author (single search-select)
    ssSetSingle(editForm, "author", data.author, data.author);

    // links
    const links = data.links || {};
    ssSetMulti(editForm, "ref_sj", links.sj_ids || [], window.ArcheoI18n.t('common.su'));
    ssSetMulti(editForm, "ref_polygon", links.polygon_names || [], "");
    ssSetMulti(editForm, "ref_section", links.section_ids || [], window.ArcheoI18n.t('field.section.id'));
    ssSetMulti(editForm, "ref_find", links.find_ids || [], window.ArcheoI18n.t('field.find.id'));
    ssSetMulti(editForm, "ref_sample", links.sample_ids || [], window.ArcheoI18n.t('field.sample.id'));

    if (bsEdit) bsEdit.show();
    navigation?.setCurrent(data.id_sketch);
  }

  function openDelete(idSketch) {
    if (deleteId) deleteId.textContent = idSketch;
    if (deleteForm) deleteForm.action = `/sketches/delete/${encodeURIComponent(idSketch)}`;
    if (bsDelete) bsDelete.show();
  }

  document.querySelectorAll(".btnEdit").forEach(btn => {
    btn.addEventListener("click", () => openEdit(btn.dataset.id));
  });

  document.querySelectorAll(".btnDelete").forEach(btn => {
    btn.addEventListener("click", () => openDelete(btn.dataset.id));
  });

  const requestedSketch = new URLSearchParams(window.location.search).get("edit_sketch");
  if (requestedSketch) {
    openEdit(requestedSketch).catch((err) => console.error(err));
  }
})();
