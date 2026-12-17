# ADR 0004 — Front-end without framework, pre-built assets

* Status: accepted (2026-12-17)
* Date: 2026-12-17

## Context

Users must not need Node.js; no CDN; < 200 KB JS + CSS; strict CSP. Interactive
needs are modest: theme toggle, collapsible sidebar, command palette, lazy widgets,
charts.

## Decision

* Vanilla JavaScript ES modules, one entry `main.js` that initialises modules found
  via `data-kora-*` attributes. No React/Vue/jQuery/htmx.
* Charts: **uPlot** (MIT, ~50 KB min, pinned), wrapped by `charts.js`; donuts and
  sparklines drawn with plain SVG (uPlot has no pie chart) to avoid a second
  library. uPlot creates no `<style>` element and sets styles only through the
  CSSOM, so it works under a strict CSP. Its licence ships in
  `static/kora/licenses/` because the bundle strips legal comments.
* CSS: Tailwind v4 (CLI, maintainers only) for Kora partials + a hand-written layer
  restyling Django's own admin markup through design tokens (CSS custom properties).
  Tailwind's Preflight is **not** applied globally (it would fight Django's CSS).
  Only Tailwind's `theme` and `utilities` layers are imported, both with
  `prefix(kora)`, and utilities are `important`: an unprefixed utility such as
  `.collapse` would collide with Django's own class names (the collapsible
  fieldsets), and `!important` lets a utility win over Django's id selectors.
* Most of the stylesheet is hand-written CSS (`frontend/src/css/*.css`): tokens
  mapped onto Django's own CSS variables (`--primary`, `--body-bg`, …) so that
  Django's pages, and third-party apps using those variables, follow the theme.
* Font: Inter variable, latin subset only (~48 KB woff2), shipped with its OFL
  licence; no other font files.
* `frontend/build.mjs` runs the Tailwind CLI, esbuild (IIFE bundles `kora.js`, deferred,
  and `kora-theme.js`, blocking) and copies the font into `src/kora/static/kora/`. Output file names are stable; cache busting is left to
  `ManifestStaticFilesStorage` in projects that use it.
* Built artefacts are **committed** (so installing from Git works and Python
  contributors need no Node). The `assets` nox session (CI job of the same name) runs
  `npm ci` + the build and fails if the result differs from the committed files; the
  budget is asserted by `tests/unit/test_assets.py` in every test session. Versions
  of the Node tools are pinned exactly in `frontend/package.json` and its lockfile.
* Django's bundled select2/jQuery (already shipped by Django for autocomplete) is
  reused only where Django already loads it; Kora's own code never depends on it.

## Consequences

* + Small, auditable, CSP friendly, no runtime toolchain.
* − More hand-written DOM code; mitigated by small modules and Playwright tests.
* − Restyling Django's DOM couples Kora to admin markup that changes between Django
  versions; version-specific selectors are documented and covered by the matrix.
