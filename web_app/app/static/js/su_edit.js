/* Shared SU editor used by listings, galleries and the Harris Matrix. */
(function () {
  "use strict";
  const t = (key, fallback, params = {}) => window.ArcheoI18n?.t(key, params) ?? fallback;

  const qs = id => document.getElementById(id);
  const normalize = value => (value || "").toString().toLowerCase().trim();

  function initLinkPicker(picker) {
    const source = qs(picker.dataset.linkSource);
    const local = source.tagName === "SELECT";
    const i18n = window.ArcheoI18n;
    const suLabel = i18n?.term("entity", "su_abbr") || "SU";
    const sectionLabel = i18n?.term("entity", "section") || "Section";
    const prefix = picker.dataset.linkKind === "section" ? sectionLabel + " "
      : picker.dataset.linkKind === "polygon" ? "" : suLabel + " ";
    const input = picker.querySelector("[data-link-search]");
    const suggestions = picker.querySelector("[data-link-suggestions]");
    const chips = picker.querySelector("[data-link-selected]");
    const status = picker.querySelector("[data-link-status]");
    let matches = [], active = -1, timer, controller, version = 0;
    const selectedIds = () => local
      ? Array.from(source.selectedOptions, option => option.value)
      : source.value.split(",").map(value => value.trim()).filter(Boolean);

    function close() {
      suggestions.hidden = true;
      suggestions.replaceChildren();
      input.setAttribute("aria-expanded", "false");
      input.removeAttribute("aria-activedescendant");
      matches = [];
      active = -1;
    }

    function cancel() {
      clearTimeout(timer);
      controller?.abort();
      version++;
      close();
      status.textContent = "";
    }

    function write(ids) {
      if (local) {
        Array.from(source.options).forEach(option => { option.selected = ids.includes(option.value); });
      } else {
        source.value = ids.join(", ");
      }
      source.dispatchEvent(new Event("change", { bubbles: true }));
    }

    function reset() {
      cancel();
      input.value = "";
      chips.replaceChildren();
      selectedIds().forEach(id => {
        const chip = document.createElement("li");
        chip.className = "badge text-bg-secondary d-inline-flex align-items-center gap-2 p-2";
        const label = document.createElement("span");
        label.textContent = prefix + id;
        const remove = document.createElement("button");
        remove.type = "button";
        remove.className = "btn-close btn-close-white flex-shrink-0 p-2";
        remove.title = t("common.remove_named", `Remove ${label.textContent}`, {label: label.textContent});
        remove.setAttribute("aria-label", remove.title);
        remove.disabled = source.disabled;
        remove.addEventListener("click", () => {
          write(selectedIds().filter(value => value !== id));
          input.focus();
        });
        chip.append(label, remove);
        chips.appendChild(chip);
      });
    }

    function add(item) {
      if (!item || source.disabled) return;
      const ids = selectedIds();
      const id = String(item.id);
      if (!ids.includes(id)) write(ids.concat(id));
      input.focus();
    }

    function show(items, more = false) {
      const selected = new Set(selectedIds());
      matches = items.filter(item => !selected.has(String(item.id)));
      matches.forEach((item, index) => {
        const button = document.createElement("button");
        button.type = "button";
        button.className = "list-group-item list-group-item-action text-break";
        button.id = `${source.id}Suggestion${index}`;
        button.tabIndex = -1;
        button.setAttribute("role", "option");
        button.setAttribute("aria-selected", "false");
        if (item.type && i18n) {
          const typeLabel = i18n.term("sj_typ", item.type);
          button.textContent = `${suLabel} ${item.id} (${typeLabel})` + (item.description ? ` - ${item.description}` : "");
        } else {
          button.textContent = item.text;
        }
        button.addEventListener("pointerdown", event => event.preventDefault());
        button.addEventListener("click", () => add(item));
        suggestions.appendChild(button);
      });
      suggestions.hidden = !matches.length;
      input.setAttribute("aria-expanded", matches.length ? "true" : "false");
      status.textContent = more ? t("su.link_more", "More matches available. Refine the search.")
        : matches.length ? "" : t("su.link_no_matches", "No matching unselected items.");
    }

    function search() {
      cancel();
      const query = input.value.trim();
      if (!query || source.disabled) return;
      if (local) {
        const normalized = normalize(query);
        const rank = option => normalize(option.value) === normalized ? 0
          : normalize(option.value).startsWith(normalized) ? 1 : 2;
        const options = Array.from(source.options).filter(option => !option.selected &&
          normalize(option.textContent).includes(normalized)).sort((a, b) => rank(a) - rank(b));
        show(options.slice(0, 20).map(option => ({ id: option.value, text: option.textContent })), options.length > 20);
        return;
      }
      const requestVersion = version;
      status.textContent = t("common.loading", "Loading...");
      timer = setTimeout(async () => {
        controller = new AbortController();
        try {
          const endpoint = window.ArcheoSuEditorConfig?.linkOptionsUrl;
          if (!endpoint) throw new Error("Missing link search URL.");
          const url = new URL(endpoint, document.baseURI);
          url.search = new URLSearchParams({ kind: picker.dataset.linkKind, q: query,
            exclude_id: qs("edit_id_sj").value });
          const response = await fetch(url, { credentials: "same-origin",
            headers: { Accept: "application/json" }, signal: controller.signal });
          if (!response.ok) throw new Error(t("su.link_search_failed", "Link search failed."));
          const data = await response.json();
          if (requestVersion === version) show(data.results || [], data.more);
        } catch (error) {
          if (requestVersion === version && error.name !== "AbortError") {
            status.textContent = t("su.link_search_error", "Unable to load matching SUs. Try again.");
          }
        }
      }, 200);
    }

    input.addEventListener("input", search);
    input.addEventListener("focus", search);
    input.addEventListener("blur", cancel);
    input.addEventListener("keydown", event => {
      if (event.isComposing) return;
      if (event.key === "Enter") {
        event.preventDefault();
        if (!suggestions.hidden) add(matches[active < 0 ? 0 : active]);
      } else if (event.key === "Escape" && input.value) {
        event.preventDefault();
        event.stopPropagation();
        input.value = "";
        cancel();
      } else if ((event.key === "ArrowDown" || event.key === "ArrowUp") && matches.length) {
        event.preventDefault();
        active = event.key === "ArrowDown" ? (active + 1) % matches.length
          : (active <= 0 ? matches.length : active) - 1;
        Array.from(suggestions.children).forEach((button, index) => {
          button.classList.toggle("active", index === active);
          button.setAttribute("aria-selected", index === active ? "true" : "false");
        });
        const button = suggestions.children[active];
        input.setAttribute("aria-activedescendant", button.id);
        button.scrollIntoView({ block: "nearest" });
      }
    });
    document.addEventListener("click", event => {
      if (!picker.contains(event.target)) cancel();
    });
    source.addEventListener("change", reset);
    source.form.addEventListener("reset", () => setTimeout(reset, 0));
    picker.closest(".modal")?.addEventListener("hidden.bs.modal", cancel);
    source._suLinkPicker = { reset };
    source.hidden = true;
    picker.querySelector("[data-link-label]").htmlFor = input.id;
    picker.querySelector("[data-link-enhanced]").hidden = false;
    reset();
  }

  function initChoiceGroups() {
    document.querySelectorAll("[data-choice-group]").forEach((group) => {
      const targetId = group.getAttribute("data-choice-target");
      const input = targetId ? qs(targetId) : null;
      const buttons = Array.from(group.querySelectorAll("[data-choice-value]"));
      if (!input || !buttons.length) return;

      function syncActiveButton() {
        const selectedValue = normalize(input.value);
        buttons.forEach((button) => {
          const acceptedValues = [button.getAttribute("data-choice-value")]
            .concat((button.getAttribute("data-choice-aliases") || "").split(","))
            .map(normalize)
            .filter(Boolean);
          const isActive = acceptedValues.includes(selectedValue);
          button.classList.toggle("active", isActive);
          button.setAttribute("aria-pressed", isActive ? "true" : "false");
        });
      }

      buttons.forEach((button) => {
        button.addEventListener("click", () => {
          input.value = button.getAttribute("data-choice-value") || "";
          input.dispatchEvent(new Event("change", { bubbles: true }));
          syncActiveButton();
        });
      });

      input.addEventListener("change", syncActiveButton);
      syncActiveButton();
    });
  }


  function toggleEditTypeFields() {
    const typ = normalize(qs("edit_sj_typ")?.value);
    const dep = qs("edit_deposit_fields");
    const neg = qs("edit_negativ_fields");
    const str = qs("edit_structure_fields");

    if (dep) dep.style.display = (typ === "deposit") ? "block" : "none";
    if (neg) neg.style.display = (typ === "negativ") ? "block" : "none";
    if (str) str.style.display = (typ === "structure") ? "block" : "none";
    document.querySelectorAll("[data-edit-su-fills]").forEach(group => {
      const visible = group.dataset.editSuFills === (typ === "negativ" ? "negative" : "fill");
      group.hidden = !visible;
      group.querySelectorAll("input, button").forEach(control => { control.disabled = !visible; });
    });
  }

  function initEditModal() {
    const modal = qs("editSuModal");
    const typ = qs("edit_sj_typ");
    if (!modal || !typ) return;
    const errorElement = qs("suEditError");
    const loading = qs("suEditLoading");
    let loadVersion = 0;
    let openVersion = 0;
    const navigation = window.ArcheoEntityNavigation?.register("editSuModal", "su", open);

    function ready(enabled) {
      modal.querySelectorAll("fieldset, button[type='submit']").forEach(control => {
        control.disabled = !enabled;
      });
    }

    function showError(message) {
      errorElement.textContent = message;
      errorElement.classList.toggle("d-none", !message);
    }

    function setOptions(id, values) {
      if (!Array.isArray(values)) return;
      const select = qs(id);
      select.replaceChildren();
      if (id === "edit_author") select.add(new Option(window.ArcheoI18n?.t("common.choose") || "-- choose --", ""));
      values.forEach(value => select.add(new Option(value, value)));
    }

    function setValue(id, value) {
      const el = qs(id);
      if (!el) return;
      if (el.dataset.structureGlossary && window.ArcheoStructureGlossaries) {
        window.ArcheoStructureGlossaries.setValue(el, value);
      } else {
        if (el.dataset.structureGlossary && value && !Array.from(el.options).some(option => option.value === value)) {
          el.add(new Option(value, value));
        }
        el.value = value ?? "";
      }
      el.dispatchEvent(new Event("change", { bubbles: true }));
    }

    function setChecked(id, value) {
      const el = qs(id);
      if (el) el.checked = Boolean(value);
    }

    function setMultiSelect(id, values) {
      const el = qs(id);
      if (!el) return;
      const selected = new Set((values || []).map((value) => String(value)));
      Array.from(el.options).forEach((option) => {
        option.selected = selected.has(option.value);
      });
      el.dispatchEvent(new Event("change", { bubbles: true }));
    }

    function joinIds(values) {
      return (values || []).join(", ");
    }

    function populate(su, options = {}) {
      setOptions("edit_author", options.authors);
      setOptions("edit_polygon_names", options.polygons);
      setValue("edit_id_sj", su.id);
      const title = qs("editSuTitle");
      if (title) title.textContent = su.id ? `#${su.id}` : "\u2014";

      setValue("edit_sj_typ", su.typ || "deposit");
      setValue("edit_recorded", su.recorded || "");
      setValue("edit_author", su.author || "");
      setValue("edit_description", su.desc || "");
      setValue("edit_interpretation", su.interpretation || "");
      setChecked("edit_docu_plan", su.docu_plan);
      setChecked("edit_docu_vertical", su.docu_vertical);

      setValue("edit_deposit_typ", su.deposit_typ);
      setValue("edit_color", su.color);
      setValue("edit_boundary_visibility", su.boundary_visibility);
      setValue("edit_structure", su.structure);
      setValue("edit_compactness", su.compactness);
      setValue("edit_deposit_removed", su.deposit_removed);

      setValue("edit_negativ_typ", su.negativ_typ);
      setValue("edit_excav_extent", su.excav_extent);
      setChecked("edit_ident_niveau_cut", su.ident_niveau_cut);
      setValue("edit_shape_plan", su.shape_plan);
      setValue("edit_shape_sides", su.shape_sides);
      setValue("edit_shape_bottom", su.shape_bottom);
      ["length", "width", "depth"].forEach(dimension => {
        setValue(`edit_negative_${dimension}_m`, su[`negative_${dimension}_m`]);
      });

      setValue("edit_structure_typ", su.structure_typ);
      setValue("edit_construction_typ", su.construction_typ);
      setValue("edit_binder", su.binder);
      setValue("edit_basic_material", su.basic_material);
      setValue("edit_length_m", su.length_m);
      setValue("edit_width_m", su.width_m);
      setValue("edit_height_m", su.height_m);

      setMultiSelect("edit_polygon_names", su.polygon_names);
      setValue("edit_below_ids", joinIds(su.below_ids));
      setValue("edit_equal_ids", joinIds(su.equal_ids));
      setValue("edit_fill_ids", joinIds(su.fill_ids));
      setValue("edit_negative_ids", joinIds(su.negative_ids));
      setValue("edit_above_ids", joinIds(su.above_ids));

      toggleEditTypeFields();
      modal.querySelectorAll("[data-link-source]").forEach(picker => {
        qs(picker.dataset.linkSource)._suLinkPicker?.reset();
      });
    }

    modal.addEventListener("show.bs.modal", event => {
      const raw = event.relatedTarget?.getAttribute("data-su");
      if (!raw) return;
      openVersion++;
      loadVersion++;
      loading.classList.add("d-none");
      showError("");
      try {
        populate(JSON.parse(raw));
        ready(true);
        navigation?.setCurrent(qs("edit_id_sj").value);
      } catch (_error) {
        ready(false);
        showError(t("su.editor_load_failed", "Failed to load SU editor data."));
      }
    });

    modal.addEventListener("hidden.bs.modal", () => {
      loadVersion++;
      loading.classList.add("d-none");
      modal.removeAttribute("aria-busy");
    });

    const once = (element, event) => new Promise(resolve => {
      element.addEventListener(event, resolve, { once: true });
    });

    async function open(id) {
      const opening = ++openVersion;
      const active = document.querySelector(".modal.show");
      if (active && active !== modal) {
        const instance = bootstrap.Modal.getOrCreateInstance(active);
        if (instance._isTransitioning) await once(active, "shown.bs.modal");
        const hidden = once(active, "hidden.bs.modal");
        instance.hide();
        await hidden;
      }
      const instance = bootstrap.Modal.getOrCreateInstance(modal);
      if (instance._isTransitioning) {
        await once(modal, instance._isShown ? "shown.bs.modal" : "hidden.bs.modal");
      }
      if (opening !== openVersion) return;
      const version = ++loadVersion;
      navigation?.clear();
      showError("");
      populate({ id, typ: "deposit" });
      ready(false);
      loading.classList.remove("d-none");
      modal.setAttribute("aria-busy", "true");
      instance.show();
      try {
        const config = window.ArcheoSuEditorConfig || {};
        const response = await fetch(config.detailUrl.replace("/0", `/${id}`), {
          headers: { Accept: "application/json" }, credentials: "same-origin"
        });
        const data = await response.json();
        if (!response.ok) throw new Error(data.error || t("su.load_failed", "Failed to load SU."));
        if (!data.editor || String(data.editor.id) !== String(id)) {
          throw new Error(t("su.editor_load_failed", "Failed to load SU editor data."));
        }
        if (version !== loadVersion) return;
        populate(data.editor, data);
        ready(true);
        navigation?.setCurrent(data.editor.id);
      } catch (error) {
        if (version === loadVersion) showError(error.message || t("su.load_failed", "Failed to load SU."));
      } finally {
        if (version === loadVersion) {
          loading.classList.add("d-none");
          modal.removeAttribute("aria-busy");
        }
      }
    }

    window.ArcheoDBSuEditor = { open };
    document.addEventListener("click", event => {
      const link = event.target.closest("a[data-su-id]");
      if (!link || event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      open(link.dataset.suId);
    });

    typ.addEventListener("change", toggleEditTypeFields);
    toggleEditTypeFields();

    const requestedId = window.ArcheoDBOpenEditSuId;
    if (requestedId) {
      const targetId = String(requestedId);
      const buttons = Array.from(document.querySelectorAll("[data-su]"));
      const btn = buttons.find((candidate) => {
        try {
          const su = JSON.parse(candidate.getAttribute("data-su") || "{}");
          return String(su.id) === targetId;
        } catch (_error) {
          return false;
        }
      });
      if (btn && window.bootstrap) {
        const instance = bootstrap.Modal.getInstance(modal) || new bootstrap.Modal(modal);
        instance.show(btn);
      }
    }
  }


  document.addEventListener("DOMContentLoaded", () => {
    document.querySelectorAll("[data-su-link-picker]").forEach(initLinkPicker);
    initChoiceGroups();
    initEditModal();
  });
})();
