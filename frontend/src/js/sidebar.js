/*
 * Sidebar: collapse to icons on desktop (remembered), off-canvas on mobile,
 * quick filter of models. Keyboard: Escape closes the mobile panel.
 */
const DESKTOP = window.matchMedia("(min-width: 1024px)");
const COLLAPSED_CLASS = "kora-sidebar-collapsed";
const OPEN_CLASS = "kora-sidebar-open";
const STORAGE_KEY = "kora.sidebar.collapsed";

function store(value) {
  try {
    window.localStorage.setItem(STORAGE_KEY, String(value));
  } catch {
    /* storage unavailable (private mode): the choice is simply not remembered */
  }
}

function setupToggle(root, sidebar, toggle, backdrop) {
  const syncExpanded = () => {
    const expanded = DESKTOP.matches
      ? !root.classList.contains(COLLAPSED_CLASS)
      : root.classList.contains(OPEN_CLASS);
    toggle.setAttribute("aria-expanded", String(expanded));
  };

  const closeMobile = () => {
    root.classList.remove(OPEN_CLASS);
    if (backdrop) backdrop.hidden = true;
    syncExpanded();
  };

  toggle.addEventListener("click", () => {
    if (DESKTOP.matches) {
      const collapsed = root.classList.toggle(COLLAPSED_CLASS);
      store(collapsed);
    } else {
      const open = root.classList.toggle(OPEN_CLASS);
      if (backdrop) backdrop.hidden = !open;
      if (open) sidebar.querySelector("a, input")?.focus();
    }
    syncExpanded();
  });

  backdrop?.addEventListener("click", closeMobile);
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && root.classList.contains(OPEN_CLASS)) {
      closeMobile();
      toggle.focus();
    }
  });
  DESKTOP.addEventListener("change", closeMobile);
  syncExpanded();
}

function setupFilter(sidebar) {
  const input = sidebar.querySelector("[data-kora-sidebar-filter]");
  if (!input) return;
  input.addEventListener("input", () => {
    const term = input.value.trim().toLowerCase();
    for (const app of sidebar.querySelectorAll("[data-kora-sidebar-app]")) {
      let visible = 0;
      for (const item of app.querySelectorAll("[data-kora-sidebar-item]")) {
        const match = !term || item.textContent.toLowerCase().includes(term);
        item.hidden = !match;
        if (match) visible += 1;
      }
      app.hidden = visible === 0;
      if (term && visible) app.open = true;
    }
  });
}

export function initSidebar(root = document.documentElement) {
  const sidebar = document.getElementById("kora-sidebar");
  const toggle = document.querySelector("[data-kora-sidebar-toggle]");
  if (!sidebar || !toggle) return;
  const backdrop = document.querySelector("[data-kora-sidebar-close]");
  setupToggle(root, sidebar, toggle, backdrop);
  setupFilter(sidebar);
}
