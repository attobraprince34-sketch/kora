/*
 * Recently viewed objects, for the command palette: each change page the user
 * opens is remembered in the browser (localStorage, one key per site and user),
 * newest first. Stored data is checked on every read: only same-origin paths.
 */
export const MAX_RECENT = 8;
const MAX_TEXT = 200;

function isEntry(value) {
  return (
    value !== null &&
    typeof value === "object" &&
    typeof value.label === "string" &&
    value.label.length > 0 &&
    value.label.length <= MAX_TEXT &&
    typeof value.model === "string" &&
    value.model.length <= MAX_TEXT &&
    typeof value.path === "string" &&
    value.path.startsWith("/") &&
    !value.path.startsWith("//") &&
    !value.path.includes("\\")
  );
}

export function loadRecent(key) {
  if (!key) return [];
  try {
    const data = JSON.parse(window.localStorage.getItem(key) || "[]");
    return Array.isArray(data) ? data.filter(isEntry).slice(0, MAX_RECENT) : [];
  } catch {
    return [];
  }
}

export function remember(key, entry) {
  if (!key || !isEntry(entry)) return;
  const others = loadRecent(key).filter((item) => item.path !== entry.path);
  try {
    window.localStorage.setItem(key, JSON.stringify([entry, ...others].slice(0, MAX_RECENT)));
  } catch {
    // Private mode or full storage: the history is a convenience, never an error.
  }
}

export function initRecent() {
  const marker = document.querySelector("[data-kora-recent]");
  if (!marker) return;
  const { key, label, model } = marker.dataset;
  remember(key, { label: label.slice(0, MAX_TEXT), model: model.slice(0, MAX_TEXT), path: window.location.pathname });
}
