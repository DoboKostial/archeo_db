/* Record navigation shared by entity editors; no saves or page redirects. */
(function () {
  "use strict";
  const t = (key, fallback, params = {}) => window.ArcheoI18n?.t(key, params) ?? fallback;
  const config = window.ArcheoEntityNavigationConfig || {};
  const registrations = new WeakMap();

  function snapshot(modal) {
    return JSON.stringify(Array.from(modal.querySelectorAll("input, select, textarea"))
      .filter(el => el.name !== "csrf_token" && el.type !== "search" &&
        !(el.closest(".search-select") && el.type !== "hidden"))
      .map(el => [el.name || el.id, el.type,
        el.type === "checkbox" || el.type === "radio" ? el.checked :
          el.multiple ? Array.from(el.selectedOptions, option => option.value) : el.value]));
  }

  function register(modalId, entity, open) {
    const modal = document.getElementById(modalId);
    const footer = modal?.querySelector(".modal-footer");
    if (!footer) return null;
    if (registrations.has(modal)) return registrations.get(modal);
    const toolbar = document.createElement("div");
    toolbar.className = "entity-navigation me-auto";
    toolbar.setAttribute("role", "group");
    toolbar.setAttribute("aria-label", t("record_nav.navigate", "Navigate records"));
    const buttons = new Map();
    [-10, -1, 1, 10].forEach(step => {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "btn btn-sm btn-outline-secondary entity-navigation-button";
      button.dataset.entityStep = step;
      button.disabled = true;
      const count = Math.abs(step);
      if (step < 0) {
        button.title = count === 1 ? t("record_nav.previous_one", "Previous 1 record")
          : t("record_nav.previous_many", `Previous ${count} records`, {count});
      } else {
        button.title = count === 1 ? t("record_nav.next_one", "Next 1 record")
          : t("record_nav.next_many", `Next ${count} records`, {count});
      }
      button.setAttribute("aria-label", button.title);
      for (let i = 0; i < (Math.abs(step) === 10 ? 2 : 1); i++) {
        const icon = document.createElement("img");
        icon.src = config.arrowIcon;
        icon.alt = "";
        icon.width = 14;
        icon.height = 14;
        icon.style.transform = `rotate(${step < 0 ? -90 : 90}deg)`;
        button.appendChild(icon);
      }
      toolbar.appendChild(button);
      buttons.set(step, button);
      button.addEventListener("click", () => navigate(step));
    });
    const status = document.createElement("span");
    status.className = "entity-navigation-status small text-muted";
    status.setAttribute("role", "status");
    toolbar.appendChild(status);
    footer.prepend(toolbar);
    let current = null, baseline = null, targets = {}, version = 0, moving = false, suspended = false;
    let controller;

    function render() {
      buttons.forEach((button, step) => {
        button.disabled = moving || targets[step] == null;
      });
    }

    async function setCurrent(id, resetBaseline = true) {
      current = id;
      suspended = false;
      if (resetBaseline) baseline = snapshot(modal);
      targets = {};
      const requestVersion = ++version;
      controller?.abort();
      controller = new AbortController();
      status.textContent = "";
      render();
      if (id == null || id === "") return;
      try {
        const url = new URL(config.url.replace("__ENTITY__", entity), document.baseURI);
        url.searchParams.set("id", id);
        const response = await fetch(url, {
          headers: { Accept: "application/json" }, credentials: "same-origin",
          signal: controller.signal
        });
        if (!response.ok) throw new Error(t("record_nav.unavailable", "Navigation unavailable."));
        const data = await response.json();
        if (requestVersion !== version) return;
        if (String(data.id) !== String(current)) throw new Error(t("record_nav.unavailable", "Navigation unavailable."));
        targets = data.targets || {};
      } catch (error) {
        if (requestVersion === version && error.name !== "AbortError") {
          status.textContent = t("record_nav.retry", "Navigation unavailable. Reopen this editor to retry.");
        }
      } finally {
        if (requestVersion === version) render();
      }
    }

    async function navigate(step) {
      const target = targets[step];
      if (moving || target == null || modal.getAttribute("aria-busy") === "true") return;
      if (baseline !== snapshot(modal) &&
          !window.confirm(t("record_nav.discard", "Discard unsaved changes and open another record?"))) return;
      moving = true;
      render();
      const locked = Array.from(modal.querySelectorAll(
        ".modal-body, .modal-footer button:not([data-bs-dismiss]):not([data-entity-step])"
      )).map(el => [el, el.inert]);
      locked.forEach(([el]) => { el.inert = true; });
      try {
        await open(target);
        modal.querySelector(".modal-body")?.scrollTo(0, 0);
      } catch (_error) {
        status.textContent = t("record_nav.open_failed", "Unable to open record. Please try again.");
      } finally {
        locked.forEach(([el, inert]) => { el.inert = inert; });
        moving = false;
        render();
      }
    }

    function clear() {
      version++;
      controller?.abort();
      targets = {};
      current = null;
      baseline = null;
      suspended = false;
      render();
    }
    modal.addEventListener("hidden.bs.modal", () => {
      version++;
      controller?.abort();
      targets = {};
      suspended = true;
      render();
    });
    // Object editors temporarily hide while editing grave attributes. Keep the
    // original baseline so those changes still require confirmation on return.
    modal.addEventListener("shown.bs.modal", () => {
      if (suspended && current != null) setCurrent(current, false);
    });
    modal.addEventListener("submit", event => {
      if (moving) {
        event.preventDefault();
        event.stopImmediatePropagation();
      }
    }, true);
    const navigation = { setCurrent, clear };
    registrations.set(modal, navigation);
    return navigation;
  }

  window.ArcheoEntityNavigation = { register };
})();
