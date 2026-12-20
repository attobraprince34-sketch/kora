/*
 * Saved views, kept in the browser (localStorage, one key per site and user).
 * A view is a change list path plus its query string (filters, search, ordering).
 * Stored data is checked on every read: only same-origin paths are ever linked.
 */
export const MAX_VIEWS = 20;
export const MAX_NAME = 60;
const TRANSIENT = ["p", "e"]; // page number and Django's error flag

/* The part of a query string worth saving: no page, no empty values, sorted keys. */
export function viewQuery(search) {
  const params = new URLSearchParams(search);
  for (const name of TRANSIENT) params.delete(name);
  const entries = [...params].filter(([, value]) => value !== "");
  entries.sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0));
  const query = new URLSearchParams(entries).toString();
  return query ? `?${query}` : "";
}

function isView(value) {
  return (
    value !== null &&
    typeof value === "object" &&
    typeof value.name === "string" &&
    value.name.length > 0 &&
    value.name.length <= MAX_NAME &&
    typeof value.title === "string" &&
    typeof value.path === "string" &&
    value.path.startsWith("/") &&
    !value.path.startsWith("//") &&
    !value.path.includes("\\") &&
    typeof value.query === "string" &&
    (value.query === "" || value.query.startsWith("?"))
  );
}

export function loadViews(key) {
  if (!key) return [];
  try {
    const data = JSON.parse(window.localStorage.getItem(key) || "[]");
    return Array.isArray(data) ? data.filter(isView) : [];
  } catch {
    return [];
  }
}

/* Returns false when the browser refuses (private mode, quota, storage disabled). */
export function storeViews(key, views) {
  try {
    window.localStorage.setItem(key, JSON.stringify(views));
    return true;
  } catch {
    return false;
  }
}

export const viewUrl = (view) => `${view.path}${view.query}`;
