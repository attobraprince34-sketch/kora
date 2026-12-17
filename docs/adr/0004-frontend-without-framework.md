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
* Charts: **uPlot** (MIT, ~50 KB min), wrapped by `charts.js`; donuts drawn with
  plain SVG (uPlot has no pie chart) to avoid a second library.
* CSS: Tailwind v4 (CLI, maintainers only) for Kora partials + a hand-written layer
  restyling Django's own admin markup through design tokens (CSS custom properties).
  Tailwind's Preflight is **not** applied globally (it would fight Django's CSS).
* esbuild bundles and minifies to `src/kora/static/kora/` (`kora.js`, `kora.css`,
  `fonts/`). Output file names are stable; cache busting is left to
  `ManifestStaticFilesStorage` in projects that use it.
* Built artefacts are **committed** (so installing from Git works and Python
  contributors need no Node). CI rebuilds and fails if the result differs from the
  committed files, and fails if the budget is exceeded.
* Django's bundled select2/jQuery (already shipped by Django for autocomplete) is
  reused only where Django already loads it; Kora's own code never depends on it.

## Consequences

* + Small, auditable, CSP friendly, no runtime toolchain.
* − More hand-written DOM code; mitigated by small modules and Playwright tests.
* − Restyling Django's DOM couples Kora to admin markup that changes between Django
  versions; version-specific selectors are documented and covered by the matrix.
