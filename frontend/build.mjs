/*
 * Builds Kora's static assets into src/kora/static/kora/ (committed, shipped in
 * the wheel). Usage: npm run build  |  npm run watch
 */
import { spawn, spawnSync } from "node:child_process";
import { copyFileSync, mkdirSync, readdirSync, rmSync } from "node:fs";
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

function copyFonts() {
  const fonts = join(out, "fonts");
  mkdirSync(fonts, { recursive: true });
  const inter = join(here, "node_modules", "@fontsource-variable", "inter");
  copyFileSync(join(inter, "files", "inter-latin-wght-normal.woff2"), join(fonts, "inter-latin-wght-normal.woff2"));
  copyFileSync(join(inter, "LICENSE"), join(fonts, "OFL.txt"));
}

// Bundled third-party code keeps its licence next to the bundle (legal comments are stripped).
function copyLicenses() {
  const licenses = join(out, "licenses");
  mkdirSync(licenses, { recursive: true });
  copyFileSync(join(here, "node_modules", "uplot", "LICENSE"), join(licenses, "uPlot.txt"));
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
buildCss();

const builds = [
  { ...scripts, entryPoints: [join(here, "src", "js", "main.js")], outfile: join(out, "kora.js") },
  { ...scripts, entryPoints: [join(here, "src", "js", "theme.js")], outfile: join(out, "kora-theme.js") },
];

if (watch) {
  for (const options of builds) await (await esbuild.context(options)).watch();
} else {
  await Promise.all(builds.map((options) => esbuild.build(options)));
}
