/*
 * Runs blocking in <head>, before the first paint (kora-theme.js):
 *  - applies the saved colour theme, using Django's own localStorage key ("theme")
 *    and data-theme attribute, so Django's toggle keeps working;
 *  - restores the collapsed sidebar;
 *  - applies the accent colours from <meta name="kora-accent*"> through the CSSOM,
 *    which a strict Content-Security-Policy allows (no inline style).
 */
const THEMES = new Set(["auto", "light", "dark"]);
export const SIDEBAR_KEY = "kora.sidebar.collapsed";

function readStorage(key) {
  try {
    return window.localStorage.getItem(key);
  } catch {
    return null;
  }
}

function meta(name) {
  const element = document.querySelector(`meta[name="${name}"]`);
  return element ? element.content : "";
}

const root = document.documentElement;
const theme = readStorage("theme");
root.dataset.theme = THEMES.has(theme) ? theme : "auto";

if (readStorage(SIDEBAR_KEY) === "true") {
  root.classList.add("kora-sidebar-collapsed");
}

const HEX = /^#(?:[0-9a-f]{3}){1,2}$/i;
const COLORS = {
  "kora-accent": "--kora-accent",
  "kora-accent-fg": "--kora-accent-fg",
  "kora-accent-text-light": "--kora-accent-text-light",
  "kora-accent-text-dark": "--kora-accent-text-dark",
};
for (const [name, property] of Object.entries(COLORS)) {
  const value = meta(name);
  if (HEX.test(value)) root.style.setProperty(property, value);
}
