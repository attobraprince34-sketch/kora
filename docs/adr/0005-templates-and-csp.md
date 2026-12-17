# ADR 0005 — Template overrides and CSP

* Status: accepted (2026-12-17)
* Date: 2026-12-17

## Context

Kora must override the minimum of Django's templates, never copy them, keep
working when a project overrides `admin/base_site.html` (very common for branding),
leave other `AdminSite`s untouched, and render without inline script or style.

## Decision

* The theme hooks into **`admin/base.html`** using Django's recursive extends
  (`{% extends "admin/base.html" %}` inside Kora's `admin/base.html` resolves to the
  next loader's template). A project's own `admin/base_site.html` still extends
  `admin/base.html`, so it gets the Kora shell and keeps its branding blocks.
* Other overrides: `admin/index.html` (dashboard), `admin/login.html`,
  `admin/pagination.html` (≈ counts), `admin/nav_sidebar.html` (Kora sidebar).
  Each one starts with `{% if not kora %}{{ block.super }}`-style guards so that a
  page rendered by another `AdminSite` (no `kora` context key) looks stock.
* No inline scripts/styles:
  * theme initialisation is an external, **non-deferred** `kora-theme.js` in `<head>`
    (prevents the flash of the wrong theme without inline code);
  * the accent colour and brand values come from a generated stylesheet
    `/admin/kora/theme.css` (cacheable, ETag = hash of settings);
  * data for JS is passed with `json_script` or `data-*` attributes.
* Django's own light/dark toggle (Django ≥ 4.2) is replaced by Kora's, which reuses
  the same `localStorage` key (`theme`) so the user's choice is preserved.

## Consequences

* + Robust to `base_site.html` customisation; minimal surface; CSP strict compatible.
* − One extra request for `theme.css` (cached).
* − Version-specific blocks (e.g. sidebar markup differences between 4.2 and 5.x)
  are handled with `{% kora_compat %}` tags fed by `compat.py`.
