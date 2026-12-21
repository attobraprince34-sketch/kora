# Changelog

All notable changes to this project are documented in this file.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
and the project adheres to [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.3.0] - 2026-12-21

Images: thumbnails, previews and the quick look (ADR 0019).

### Added

- Image thumbnails: a change list whose model has an `ImageField` starts with a
  40 × 40 thumbnail, linked to the object like its name. Only when `list_display`
  is Django's default; exports write the image's path. Choose the field with
  `ModelAdmin.kora_image_field` (`None` for no thumbnail), give a lighter image
  with `kora_image_url(obj)`. Feature `image_thumbnails`, system check `kora.E005`.
- Image previews on change forms: every `ImageField`, in the form and in its
  inlines, shows the stored image above Django's file input, and the newly
  chosen image before saving. Widgets set by `formfield_overrides` are kept.
  Feature `image_preview`.
- The quick look shows the object's image above its fields, when the change form
  shows the image field (or the admin gives one with `kora_image_url`).
- The demo's products have images, drawn by `seed_demo`.

### Fixed

- Labels of fields made of several inputs (files, split date and time), a
  `<legend>` on Django 5+, look like the other labels.
- The quick look button is placed next to the object's name and named after it,
  also when another column (such as a thumbnail) links to the object first.

## [0.2.0] - 2026-12-21

First release on PyPI.

### Added

- Releases are published by GitHub Actions when a version tag is pushed: TestPyPI,
  an install check, then PyPI, with trusted publishing (ADR 0018).
- Benchmarks (`example_project/benchmark.py`, docs page "Benchmarks"): the demo
  admin with and without Kora on PostgreSQL. Forms with large foreign keys go from
  about 2 s and 1 MB of HTML to about 40 ms and 30 KB.
- Spanish, Portuguese and German translations of every Kora string. The demo
  offers the five languages in its user menu.
- Kora Doctor (ADR 0012): `manage.py kora_doctor` and a page for superusers
  (user menu, `/admin/kora/doctor/`) audit every `ModelAdmin`. They report
  missing indexes on filters and ordering, substring searches on large tables,
  columns and `__str__` methods that query for every row, models absent from the
  search, and relation filters over large tables. Each finding has a stable code,
  a severity, a health score and the code that fixes it. `--format json` and
  `--fail-on` support CI. New setting `KORA["doctor"]`.
- Date range filters: a date field named in `list_filter` gets a "from … to …"
  form below Django's shortcuts, with the same URLs (`kora.filters.DateRangeListFilter`,
  feature `date_range_filter`).
- Saved views (ADR 0013): save the filters, search and ordering of a change list
  under a name, open them from the list or the command palette. Kept in the
  browser, per site and user. New setting `KORA["saved_views"]`.
- Quick look (ADR 0014): an eye button on each change list row opens a side
  panel with the object's fields. New setting `KORA["quick_peek"]`.
- Related objects (ADR 0014): change pages end with the models pointing to the
  object, counted, with links to the filtered list and to a pre-filled add form.
  New setting `KORA["related_objects"]`.
- Excel export (ADR 0017): an "Export selected … as Excel" action on every change
  list writes a real `.xlsx` with the standard library only. Numbers, booleans,
  dates and times stay typed; the header is bold, frozen and filtered. Feature
  `xlsx_export`.
- Language choice in the user menu: the project's `LANGUAGES`, each in its own
  name, when `LocaleMiddleware` is installed. Uses Django's `set_language` behind
  `admin_view`, no `urls.py` change. New setting `KORA["language_switcher"]`.
- Custom dashboard widgets: subclass `kora.dashboard.KpiWidget`,
  `DistributionWidget` or `ListWidget`, implement one method and `register` it.
  Shown only to users who can view the widget's `models`.
- Keyboard shortcuts (ADR 0015): `/` to search, `j` / `k` through list rows,
  `Enter` / `o` to open, `x` to select, `p` for a quick look, `n` to add,
  `g h` for the dashboard, `Ctrl+S` / `⌘S` to save and continue, `?` for the
  list. New setting `KORA["keyboard_shortcuts"]`.
- Command palette: recently viewed objects (kept in the browser) and actions
  (switch the theme, keyboard shortcuts, Kora Doctor, log out).
- Model icons in the sidebar, from a bundled Lucide sprite: guessed from model
  names, or chosen with `ModelAdmin.kora_icon`.

### Changed

- Row estimates are cached for 60 seconds: a change list read the catalog up to
  three times per request.
- Kora Doctor badges read "Critical 2" rather than "2 critical", which suits
  every language. KPI values and ring totals shrink to fit long units such as
  "137,1 Mio.".
- New design (ADR 0011): an icon rail sidebar that expands to labels, a greeting
  and period selector, KPI cards with a filled trend, the period's activity as
  stacked columns, distributions as solid rings, a ranked top list and a compact
  activity table. Flat colours only, no gradients. Outfit replaces Inter.
- Every colour now derives from `KORA["accent"]` (`kora.design`), with WCAG AA
  contrast for any accent in both themes. The default accent is a calm night
  blue, `#2f5bea` (`#5b7cfa` in the dark theme), that suits most brands. It was
  indigo `#4f46e5`.
- Charts use the accent, green and red (with accent shades), checked for
  colour-blind readers. KPI variations are green when they rise and red when
  they fall, and the Kora Doctor score ring turns green when healthy.
- Kora Doctor page redesigned as cards: admins to fix with a "what first"
  banner, overall health, scores by admin as columns and findings by severity,
  then the details.
- Login page: two flat bands, a centred card and a mascot that follows the
  username and covers its eyes while the password is typed. The page also has a
  show / hide password button and a Caps Lock warning.
- The asset budget is now checked per page (CSS, JS, icons and font < 200 KB). The
  dashboard script is a separate file, loaded only on the index.

### Removed

- uPlot: the figures are drawn without a chart library.

## [0.1.0] - 2026-12-18

First release.

### Added

- Project foundation: `src/` layout, hatchling build, `KoraConfig`, typed
  `KoraSettings` built from the optional `KORA` setting, Django system checks
  (`INSTALLED_APPS` order, unknown or invalid settings), `kora.compat`.
- Test project (`tests/testapp`), nox matrix, GitHub Actions CI, pre-commit.
- Query-free model introspection (`kora.introspection`): reference date field,
  choices, booleans, numerics, foreign keys and searchable fields, with the
  `kora_date_field` override and the `kora.E002` system check.
- Augmentation engine: every admin registered on `admin.site` is replaced by a
  generated `Kora<Admin>` subclass, triggered on the first `get_urls()` call;
  customisations are never overridden, failures keep the original admin, and an
  augmentation that would add admin check errors is reverted.
- `smart_list_display` feature: useful columns instead of the default `__str__`.
- `select_related` feature: joins exactly the relations shown in change lists
  (nullable FKs and `a__b` lookups included), removing N+1 queries.
- Opt-outs: `kora_enabled = False`, `kora_disabled_features`,
  `KORA["disabled_features"]`; system checks `kora.W004` and `kora.W005`.
- Row estimates from PostgreSQL and MySQL/MariaDB statistics (`kora.db`) and
  `EstimatedCountPaginator`: unfiltered change lists of large tables run no
  `COUNT(*)` (`estimated_count` feature).
- `fk_autocomplete` feature: foreign keys to large tables use an autocomplete or a
  raw id input; Kora's `/admin/kora/fk-search/` endpoint serves admins without
  `search_fields`, with Django's permission model.
- Theme: top bar, collapsible sidebar (filter, mobile off-canvas), dark mode
  through Django's own toggle, Inter font, toasts, restyled change lists, forms and
  login page; `KORA` `brand`, `logo` and `accent` settings (contrasting text
  colour computed for WCAG AA). Compatible with a strict CSP (no inline script or
  style, `csp_nonce` honoured on Django 6+). Other `AdminSite`s stay stock.
- "≈ estimated" badge on change lists paginated with a row estimate.
- Dashboard on the admin index: KPI cards (total, variation over 7/30/90 days,
  sparkline, `kora_kpi_sum`), activity curve, donuts, top list, recent activity.
  Widgets load lazily from `/admin/kora/widget/<id>/`, only for models the user
  can view, on the admins' `get_queryset`, cached globally or per user;
  `kora_dashboard` admin attribute, `kora.dashboard.invalidate()`, system checks
  `kora.E003` and `kora.E004`.
- Command palette (`Ctrl+K` / `⌘K`, top bar button): every page the sidebar offers
  and a global object search (`/admin/kora/search/`) over the visible admins that
  declare `search_fields`, with their own `get_search_results` and `get_queryset`
  and per-object view permission; results capped, accessible combobox.
- `csv_export` feature: a streaming "Export selected … as CSV" action on every
  change list, with the change list's columns, readable values and protection
  against formula injection.
- French and English translations of every Kora string (`kora/locale`), with the
  `i18n` nox session and CI check.
- `inline_fk_autocomplete` feature: foreign keys to large tables in inlines get
  the same autocomplete or raw id widgets as in forms; Kora's search endpoint
  accepts models only edited through an inline (their model permissions apply).
- Playwright smoke tests (`nox -s e2e`): login, dashboard, error states, command
  palette, theme, change list and CSV download, forms, mobile sidebar, French.
- Demo project (`example_project/`): a shop whose admin is plain Django, and a
  deterministic `seed_demo` command (100,000 orders by default, no extra
  dependency); its smoke tests run against the built wheel (`nox -s example`).
- Documentation site (MkDocs Material, `nox -s docs`), getting-started and
  development guides, screenshots and a comparison table in the README.

### Changed

- Accessibility (WCAG 2.2 AA, tested): links use an accent colour computed per
  theme to stay readable on every background whatever the configured accent;
  button text on the accent is white or black (was near-black, too light on
  mid-tone accents); form fields have a 3:1 border; the light "success" colour is
  slightly darker.

### Fixed

- Theme: the top bar collapsed into a column below 1024px (Django's responsive
  `#header` rules won), and the light/dark toggle icon was invisible.
- `assets` nox session / CI job: the committed build must match the sources.
- The close button of messages was labelled from the page language in JavaScript
  ("Fermer"/"Close" only); it now uses the translated catalog. The palette no
  longer says "1 results".
- Dashboard donuts: in narrow cards the legend moves below the chart instead of
  cutting its labels.

[Unreleased]: https://github.com/attobraprince34-sketch/kora/compare/v0.3.0...HEAD
[0.3.0]: https://github.com/attobraprince34-sketch/kora/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/attobraprince34-sketch/kora/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/attobraprince34-sketch/kora/releases/tag/v0.1.0
