/*
 * Builds Kora's static assets into src/kora/static/kora/ (committed, shipped in
 * the wheel). Usage: npm run build  |  npm run watch
 */
import { spawn, spawnSync } from "node:child_process";
import { copyFileSync, mkdirSync, readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import * as esbuild from "esbuild";

const here = dirname(fileURLToPath(import.meta.url));
const out = join(here, "..", "src", "kora", "static", "kora");
const watch = process.argv.includes("--watch");
const target = ["chrome111", "firefox121", "safari16.4", "edge111"];

function buildCss() {
  const cli = join(here, "node_modules", "@tailwindcss", "cli", "dist", "index.mjs");
  const args = [cli, "-i", join(here, "src", "css", "kora.css"), "-o", join(out, "kora.css"), "--minify"];
  if (watch) {
    spawn(process.execPath, [...args, "--watch"], { stdio: "inherit" });
    return;
  }
  const result = spawnSync(process.execPath, args, { stdio: "inherit" });
  if (result.status !== 0) process.exit(result.status ?? 1);
}

// Kora's typeface: Outfit (variable, Latin subset).
const FONTS = {
  "outfit": "outfit-latin-wght-normal.woff2",
};

function copyFonts() {
  const fonts = join(out, "fonts");
  mkdirSync(fonts, { recursive: true });
  for (const [name, file] of Object.entries(FONTS)) {
    const source = join(here, "node_modules", "@fontsource-variable", name);
    copyFileSync(join(source, "files", file), join(fonts, file));
    copyFileSync(join(source, "LICENSE"), join(fonts, `OFL-${name}.txt`));
  }
}

// Bundled third-party code keeps its licence next to the bundle (legal comments are stripped).
function copyLicenses() {
  const licenses = join(out, "licenses");
  mkdirSync(licenses, { recursive: true });
  copyFileSync(join(here, "node_modules", "lucide-static", "LICENSE"), join(licenses, "lucide.txt"));
}

// Lucide icons used by Kora, as one SVG sprite of <symbol>s referenced with <use>.
// Must list exactly kora.icons.ICONS (a test compares them).
const ICONS = [
  "activity", "arrow-down-right", "arrow-right", "arrow-up-right", "banknote", "bell",
  "book-open", "box", "briefcase", "building-2", "calendar-days", "car", "chart-line", "check",
  "chevron-down", "circle-alert", "command", "credit-card", "external-link", "eye", "eye-off",
  "file-text", "folder", "gift", "globe", "graduation-cap", "grip-vertical", "heart", "house", "image",
  "key-round", "layout-dashboard", "list", "list-checks", "lock", "log-out", "mail",
  "map-pin", "message-square", "monitor", "moon", "move-right", "music", "newspaper",
  "package", "panel-left", "pencil", "plane", "plus", "receipt", "search", "settings",
  "shield-check", "shopping-cart", "sliders-horizontal", "sparkles", "star", "store", "sun", "tags", "ticket",
  "trash-2", "trending-down", "trending-up", "truck", "user", "user-round", "users", "utensils", "video", "wallet",
  "warehouse", "x", "zap",
];

function buildSprite() {
  const symbols = ICONS.map((name) => {
    const source = readFileSync(join(here, "node_modules", "lucide-static", "icons", `${name}.svg`), "utf8");
    const body = source.slice(source.indexOf(">", source.indexOf("<svg")) + 1, source.lastIndexOf("</svg>"));
    const shapes = body.replace(/\s*\n\s*/g, "");
    return `<symbol id="${name}" viewBox="0 0 24 24">${shapes}</symbol>`;
  });
  const sprite = `<svg xmlns="http://www.w3.org/2000/svg" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${symbols.join("")}</svg>\n`;
  writeFileSync(join(out, "icons.svg"), sprite);
}

const scripts = {
  bundle: true,
  minify: true,
  format: "iife",
  target,
  legalComments: "none",
  logLevel: "info",
};

// Empty the output folder (not remove it: an open handle on Windows would fail).
mkdirSync(out, { recursive: true });
for (const entry of readdirSync(out)) rmSync(join(out, entry), { recursive: true, force: true });
copyFonts();
copyLicenses();
buildSprite();
buildCss();

const builds = [
  { ...scripts, entryPoints: [join(here, "src", "js", "main.js")], outfile: join(out, "kora.js") },
  { ...scripts, entryPoints: [join(here, "src", "js", "theme.js")], outfile: join(out, "kora-theme.js") },
  // Charts (uPlot) only load on the dashboard: the per-page budget stays small.
  { ...scripts, entryPoints: [join(here, "src", "js", "dashboard-entry.js")], outfile: join(out, "kora-dashboard.js") },
];

if (watch) {
  for (const options of builds) await (await esbuild.context(options)).watch();
} else {
  await Promise.all(builds.map((options) => esbuild.build(options)));
}
