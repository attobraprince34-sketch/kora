# ADR 0005: Template overrides and CSP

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
* Inside `admin/base.html`, Kora only fills existing blocks: `blockbots` (meta tags
  and assets, which every page renders inside `<head>`), `bodyclass`, `header` (top
  bar, which keeps Django's `branding`, `welcome-msg`, `userlinks` and `nav-global`
  blocks so customisations of them still apply) and `nav-sidebar`.
* Other overrides, each extending the template it overrides: `admin/base_site.html`
  (Kora branding), `admin/index.html` (keep the sidebar; dashboard in phase 6) and
  `admin/change_list.html` (an "≈ estimated" badge in the `pagination` block, rather
  than copying `pagination.html`). The login page needs no override: it extends
  `admin/base.html` and its view calls `each_context`.
* Every block falls back to `{{ block.super }}` when the `kora` context key is
  missing: pages of another `AdminSite`, or a failure while building the context
  (logged), render stock.
* No inline scripts/styles:
  * theme initialisation is an external, **non-deferred** `kora-theme.js` in `<head>`
    (prevents the flash of the wrong theme without inline code);
  * the accent colour and its contrasting foreground (computed in `kora/ui.py` to
    meet WCAG AA) are emitted as `<meta name="kora-accent">` /
    `<meta name="kora-accent-fg">` tags (plus per-theme link colours, ADR 0010); `kora-theme.js` copies them into CSS custom
    properties through the CSSOM, which a CSP does not restrict. This replaces the
    `theme.css` endpoint first planned: no extra request, no cache invalidation;
  * on Django ≥ 6.0, when the CSP middleware and context processor are enabled,
    Kora's `<script>` and `<link>` tags carry `csp_nonce`, so `'nonce-…'` policies
    work too. Kora tests `csp_nonce is not None` rather than its truthiness: Django
    6.0's `LazyNonce` is falsy until something else generated it, and Django 6.0's
    own admin templates never do (6.1's do), so a truthiness test would silently
    drop the nonce;
  * data for JS is passed with `json_script` or `data-*` attributes.
* Django's own light/dark/auto toggle (`admin/color_theme_toggle.html`, Django ≥ 4.2)
  is kept and placed in the top bar; Kora's CSS reads the same `data-theme`
  attribute, so there is a single source of truth and the user's choice persists.

## Consequences

* + Robust to `base_site.html` customisation; minimal surface; CSP strict compatible.
* − Restyling relies on Django's admin markup and CSS variables, which are stable
  across 4.2 to 6.1; differences are absorbed in CSS selectors and covered by the
  test matrix. No template tag was needed for version differences.
