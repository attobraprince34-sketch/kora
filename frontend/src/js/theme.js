/*
 * Runs blocking in <head>, before the first paint (kora-theme.js):
 *  - applies the saved colour theme, using Django's own localStorage key ("theme")
 *    and data-theme attribute, so Django's toggle keeps working;
 *  - restores the expanded sidebar;
 *  - applies the colours from <meta name="kora-design"> through the CSSOM, which a
 *    strict Content-Security-Policy allows (no inline style).
 */
const THEMES = new Set(["auto", "light", "dark"]);
export const SIDEBAR_KEY = "kora.sidebar.expanded";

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
  root.classList.add("kora-sidebar-expanded");
}

/*
 * The colours (light and dark), derived from the accent and contrast-checked by
 * the server, arrive as JSON in <meta name="kora-design">. They become one
 * constructed stylesheet (CSSOM: allowed by a strict CSP), so that Django's theme
 * toggle keeps switching between them with no reload.
 */
const HEX = /^#[0-9a-f]{6}$/i;
const NAME = /^[a-z0-9-]+$/;

function declarations(tokens) {
  return Object.entries(tokens || {})
    .filter(([name, value]) => NAME.test(name) && HEX.test(value))
    .map(([name, value]) => `--kora-${name}:${value};`)
    .join("");
}

function designSheet(design) {
  const light = declarations(design.light);
  const dark = declarations(design.dark);
  return (
    // Same specificity as tokens.css (html[data-theme]), later in the cascade: wins.
    `:root,html[data-theme]{${light}}` +
    `html[data-theme="dark"]{${dark}}` +
    `@media (prefers-color-scheme: dark){html:not([data-theme="light"]):not([data-theme="dark"]){${dark}}}`
  );
}

function applyDesign() {
  let design;
  try {
    design = JSON.parse(meta("kora-design") || "null");
  } catch {
    return;
  }
  if (!design || typeof design !== "object") return;
  if ("adoptedStyleSheets" in document) {
    const sheet = new CSSStyleSheet();
    sheet.replaceSync(designSheet(design));
    document.adoptedStyleSheets = [...document.adoptedStyleSheets, sheet];
  } else {
    for (const [name, value] of Object.entries(design.light || {})) {
      if (NAME.test(name) && HEX.test(value)) root.style.setProperty(`--kora-${name}`, value);
    }
  }
}

applyDesign();
