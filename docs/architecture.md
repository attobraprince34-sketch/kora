# Architecture

> Status: **draft (Phase 0)**, pending maintainer validation.
> Decisions referenced here are recorded in [`docs/adr/`](adr/).

## 1. Goal in one sentence

Kora turns the *existing* `django.contrib.admin` default site into a modern, fast
dashboard **without the developer changing any code** beyond adding `"kora"` to
`INSTALLED_APPS` (before `django.contrib.admin`).

## 2. Guiding constraints

| Constraint | Consequence on the design |
|---|---|
| Zero config | Everything is derived from introspection; `settings.KORA` and `kora_*` attributes are optional overrides. |
| Never break the admin | Every Kora entry point is wrapped in a fail-safe boundary: on exception, log to `logging.getLogger("kora")` and fall back to Django's behaviour. |
| Never override a customisation | A feature only touches a method/attribute that the developer's class hierarchy has **not** defined (checked by MRO comparison against `django.contrib.admin.ModelAdmin`). |
| No global monkey-patching | Augmentation creates **subclasses** of registered admin classes (ADR 0001). The only instance-level wrapping is on the `admin.site` *instance* (`get_urls`, `each_context`), see ADR 0002. |
| Zero runtime dependency except Django | Front-end assets are pre-built and shipped in the wheel (ADR 0004). |
| Strict CSP | No inline `<script>`/`style=""` in Kora templates; data passed with `json_script`; accent colour passed with `<meta>` tags and applied through the CSSOM (ADR 0005). |
| One place knows Django versions | `kora/compat.py` (ADR 0007). |

## 3. Layers

Dependencies point **downwards only**. This is enforced by a test that parses
imports (an `import-linter`-style contract implemented with `ast`, so no extra
dependency is needed).

```mermaid
flowchart TD
    subgraph Web["Web layer"]
        V[views.py / urls.py / templatetags]
    end
    subgraph Services["Service layer"]
        D[dashboard/]
        S[search/]
        DR[doctor/]
        A[augment/ engine + features]
    end
    subgraph Foundation["Foundation layer"]
        I[introspection/]
        DB[db/ counting strategies]
        P[paginator.py]
        F[filters.py]
        PERM[permissions.py]
    end
    subgraph Base["Base layer"]
        C[conf.py]
        X[compat.py]
    end

    V --> D & S & PERM
    A --> I & DB & P
    D --> I & DB & PERM
    S --> I & PERM
    DR --> I & DB
    P --> DB
    I --> X
    DB --> X
    PERM --> X
    D & S & A & I & DB --> C
    BOOT[apps.py → bootstrap.py] --> A & V & C
```

ASCII fallback:

```
 apps.py ─► bootstrap.py ─► conf ─► augment ─► urls
                                    │
 views / urls / templatetags        │
        │                           ▼
        ├──► dashboard ──┐   introspection ◄──┐
        ├──► search ─────┼──►  db (counting)  │
        └──► permissions ┘      paginator ────┘
                                    │
                              compat / conf
```

### Rules

1. `views.py` contains no business logic: parse/validate GET parameters
   (whitelist), check permissions via `permissions.py`, call a service,
   serialise the result.
2. `introspection/` performs **no SQL**. `build_profile(model)` is pure and
   memoised per model class.
3. `db/` is the only package that issues vendor-specific SQL (catalog queries for
   estimated counts). Table names go through `connection.ops.quote_name`, values
   are always bound parameters.
4. `compat.py` is the only module allowed to read `django.VERSION` or to touch
   private Django APIs (`AdminSite._registry`, ChangeList internals…).

## 4. Runtime lifecycle

```
Django startup
 ├─ KoraConfig.ready()                       (kora is BEFORE admin in INSTALLED_APPS,
 │   ├─ build KoraSettings (never raises)      so admin.autodiscover() has NOT run yet)
 │   ├─ register system checks
 │   └─ install hooks on the admin.site instance:
 │        get_urls  → wrapped (prepends Kora routes + triggers augmentation)
 │        each_context → wrapped (adds the "kora" context, marks pages as Kora-enabled)
 ├─ AdminConfig.ready() → autodiscover()     (all admin.py modules register their admins)
 └─ … other apps
First URLconf load (first request, or `check --deploy`, or test client)
 └─ admin.site.urls → wrapped get_urls()
      └─ bootstrap.ensure_augmented(admin.site)   (idempotent, thread-safe)
           for each (model, admin) in compat.get_registry(site):
               ctx = AugmentContext(model, type(admin), profile, settings)
               features = [f for f in registry.enabled() if f.applies(ctx)]
               Sub = type(f"Kora{AdminCls.__name__}", (*mixins, AdminCls), attrs)
               compat.replace_registered_admin(site, model, Sub(model, site))
               (on any exception: keep the original admin, log at ERROR)
```

Why augmentation happens at URLconf load and not in `ready()`: `ready()` methods run
in `INSTALLED_APPS` order, and `"kora"` must come first (template precedence), so at
that point no `ModelAdmin` is registered yet. The URLconf is always loaded before
any admin view can run, and after every `admin.py` was imported. See ADR 0002.

## 5. Augmentation engine (`augment/`)

* `base.Feature`: abstract class: `key`, `applies(ctx)`, `mixin(ctx)`, `attrs(ctx)`;
  `AugmentContext(model, admin_class, profile, settings, site)`.
* `base.is_customised(cls, name)`: the first class of the MRO defining `name` wins;
  customised unless that class is `ModelAdmin`/`BaseModelAdmin`. Kora's own classes
  (marked `_kora_internal`) are skipped, so augmenting twice is stable.
* `registry.FeatureRegistry`: ordered features; `default_registry()` lists them.
  `KORA["disabled_features"]` and `ModelAdmin.kora_disabled_features` filter them;
  `kora_enabled = False` skips the model entirely.
* `engine.AugmentationEngine`: per admin: build the context, collect contributions
  (a feature raising is logged and skipped), create
  `Kora<Admin>(*mixins, Admin)`, run Django's admin checks on it (revert if it adds
  errors), then swap the instance in the registry. Result statuses: `augmented`,
  `unchanged`, `already_augmented`, `opted_out`, `failed`, `reverted`.

| Feature | What it does | Never applies when |
|---|---|---|
| `smart_list_display` | Replaces Django's default `("__str__",)` by `__str__` + first FK, first choices field, first boolean, date field (max 4). | `list_display` / `get_list_display` customised, or nothing to add. |
| `image_thumbnails` | Puts a 40 × 40 thumbnail of the model's first `ImageField` (or `kora_image_field`) first in the change list, linked with the next column unless `list_display_links` is chosen. Exports write the image path (ADR 0019). | No `ImageField`, `kora_image_field = None`, or `list_display` / `get_list_display` customised. |
| `image_preview` | Image fields of the change form, and of inlines that have some, use `KoraImageInput`: Django's `AdminFileWidget` markup below a preview of the stored image; `image-input.js` previews a chosen file. Only a plain `AdminFileWidget` is swapped (ADR 0019). | No `ImageField` in the form or in the declared inlines; `formfield_for_dbfield` customised (per admin or inline), `get_inlines` customised (inlines only). |
| `select_related` | `get_list_select_related()` returns the exact relation paths displayed in `list_display` (nullable FKs and `a__b` lookups included); falls back to Django's value on error. | Model has no FK, or `list_select_related`, `get_list_select_related`, `get_changelist`, `get_changelist_instance` customised. |
| `estimated_count` | `EstimatedCountPaginator`; on tables whose estimate reaches the threshold, skips Django's extra unfiltered count. | `paginator` / `get_paginator` customised (the full-count part also when `show_full_result_count` is). |
| `fk_autocomplete` | Per request, FKs to tables above the threshold get Django's autocomplete widget (related admin with `search_fields`), Kora's (without), or a raw id input (unregistered / not viewable). | Model has no FK; `formfield_for_foreignkey` customised; per field: in `autocomplete_fields`, `raw_id_fields`, `radio_fields`, or a `widget` passed explicitly. |
| `inline_fk_autocomplete` | The parent's `get_inlines` returns `Kora<Inline>(FkAutocompleteMixin, Inline)` subclasses (built once), so inlines get the same widgets. | No inlines; `get_inlines` customised; `fk_autocomplete` disabled in settings. Per inline: `formfield_for_foreignkey` customised, `kora_enabled = False`, either key in `kora_disabled_features`, no FK. |
| `csv_export` | Adds a streaming "Export as CSV" action with the change list's columns, for users with the view permission. | `get_actions` customised. At runtime: `actions = None`, popups, or an action named `kora_export_csv` already exists. |
| `xlsx_export` | Adds an "Export as Excel" action: same columns and rules, typed cells written by `kora.xlsx` (standard library). | Same as `csv_export`, with `kora_export_xlsx`. |
| `date_range_filter` | Turns bare date names of `list_filter` into `kora.filters.DateRangeListFilter`: Django's shortcuts plus a "from … to …" form (see [Change lists](change-lists.md)). | `get_list_filter` customised, or no bare date name. Per entry: a filter class given or registered for the field is kept. |

Why `select_related` is still useful on recent Django: up to 6.0 the change list
calls `select_related()` without arguments when a FK is displayed, which skips
nullable FKs (N+1) and joins every non-null FK recursively; 6.1 joins the FK
columns of `list_display` but not lookups such as `order__customer__email`.
Callables in `list_display` cannot be analysed and are left alone.

## 6. Introspection (`introspection/`)

`build_profile(model, date_field=None) -> ModelProfile` is pure (no SQL, proven by a
`django_assert_num_queries(0)` test). `get_profile()` is the cached, fail-safe entry
point used by the other layers: on error it logs and returns an empty profile.

`ModelProfile` (frozen dataclass):

```
model, label           : the model class and "app_label.ModelName"
date_field             : DateFieldInfo(name, reason, has_time) | None
choice_fields          : tuple[str, ...]
boolean_fields         : tuple[str, ...]
numeric_fields         : tuple[str, ...]
foreign_keys           : tuple[ForeignKeyInfo(name, related_label, nullable), ...]
searchable_fields      : tuple[str, ...]
```

Rules (`heuristics.py`, one function per rule, one test per rule). Only concrete,
non-primary-key columns are considered.

| Profile entry | Rule |
|---|---|
| Date field | `kora_date_field` (if it names a date field) > `auto_now_add=True` > known names `created_at`, `created`, `date_joined`, `timestamp`, `date` (in this order) > first `DateTimeField` > first `DateField`. `auto_now=True` fields (modification dates) are never chosen automatically. |
| Choices | Non-relational fields with `choices`. |
| Booleans | `BooleanField` (nullable included). |
| Numerics | Integer, decimal and float fields without `choices`; primary and foreign keys excluded. |
| Foreign keys | Forward `ForeignKey` / `OneToOneField`, except multi-table inheritance parent links and unresolved lazy references. |
| Searchable | `CharField` and subclasses (`EmailField`, `SlugField`…), unique ones first; `TextField` (too costly to scan), choices fields and names containing `password`, `secret`, `token`, `api_key`, `hash`, `otp` are excluded. |

## 7. Database counting (`db/`)

`CountStrategy` protocol: `estimate(model) -> int | None`. Selected from
`connection.vendor` (per database alias). PostgreSQL reads `pg_class.reltuples`,
MySQL/MariaDB reads `information_schema.TABLES.TABLE_ROWS`, everything else
returns `None` (→ real count). `None` also when the catalog has no statistics
(`reltuples < 0`, partitioned parent, view…). See ADR 0003.

## 8. Dashboard (`dashboard/`)

See ADR 0008. Modules:

| Module | Role |
|---|---|
| `widgets.py` | `WidgetSpec` (kind, title, model labels, field) and `DashboardLayout`; limits and periods. |
| `builders.py` | Pure: `Candidate`s (profile + `kora_dashboard` / `kora_kpi_sum`) → `DashboardLayout`. |
| `queries.py` | ORM aggregations: rows or sums per day (`TruncDate` in the current time zone), totals, group counts. |
| `payloads.py` | JSON data of each kind, from the admins' querysets. |
| `cache.py` | Versioned keys, scope (global / per user), generation counter for `invalidate()`. |
| `custom.py` | Public API of custom widgets: `KpiWidget`, `DistributionWidget`, `ListWidget`, `register`; payload validation. |
| `service.py` | `DashboardRequest` (visible admins of a request), `dashboard_view`, `widget_payload`. |

Flow: `each_context` adds a `LazyDashboard` to the `kora` context; only
`admin/index.html` resolves it, so other pages pay nothing. The index renders
skeletons; `dashboard.js` fetches each widget from
`/admin/kora/widget/<widget_id>/?range=7|30|90`. The endpoint rebuilds the layout
for the request and serves the id only if it is part of it. Aggregations:

* always run on `model_admin.get_queryset(request)` (respects row-level filtering);
* are cached under a key holding Kora's version, a generation, the widget, the
  period, the current day, time zone, language and a scope: `"global"` unless an
  admin involved customises `get_queryset`, then the user;
* are bounded: 4 KPIs, 4 series, 2 donuts, 1 top list, 10 activity entries,
  90-day periods filtered on the reference date.

## 8b. Command palette and global search (`search/`)

`ui.palette_context` turns the `available_apps` Django already computed for the
page (module and model permissions applied) into navigation items, injected with
`json_script`; `palette.js` filters them locally. Object search hits
`/admin/kora/search/?q=` (only parameter, 2 to 100 characters): `search_objects`
queries, in `label_lower` order, at most 10 visible admins that declare
`search_fields`, through `get_search_results(request, get_queryset(request), q)`,
5 rows per model and 20 in all, each row re-checked with
`has_view_permission(request, obj)`. Each model runs in a savepoint; a failure is
logged and skipped. See ADR 0009.

## 8c. Kora Doctor (`doctor/`)

`diagnose(site, settings, request)` runs the static rules (admin options, model
indexes, table sizes from `approximate_count`) and, given a request, the row
checks: `probe` builds the real change list, renders 5 rows and records queries
with `connection.execute_wrapper`, in a transaction that is always rolled back.
Every rule is isolated (a failure is logged and skipped). Entry points:
`manage.py kora_doctor` (layer `management`) and the superuser-only
`/admin/kora/doctor/` view, whose cards and charts are shaped by
`doctor/page.py` (`build_page`). See ADR 0012 and [Kora Doctor](doctor.md).

## 8d. Saved views

Saved views live in the browser (`localStorage`, key `kora.views.<site>.<user
pk>`, built by `ui.views_key`). `views.js` draws the bar of change lists from
`kora-views-data` (`json_script`) and `palette.js` lists them; both read through
`views-store.js`, which drops any entry whose path is not a same-origin path.
The server never reads them. See ADR 0013.

## 8e. Objects (`objects/`)

`find_object` reads an object as the change page does: registered admin,
module and view permissions, `get_object()` (so `get_queryset(request)`), then
`has_view_permission(request, obj)`. `related_groups` counts the reverse
relations of models the user may view, through each related admin's
`get_queryset(request)`, one savepoint each. `peek` reads the fields of
`get_fieldsets` with Django's `lookup_field` / `display_for_field`, as plain text.
Endpoints: `/admin/kora/related/` and `/admin/kora/peek/`, both taking only
`model=app_label.model_name` and `id`. See ADR 0014.

## 8f. Keyboard and palette commands

`shortcuts.js` reads `kora-shortcuts-data` (`json_script`, from
`ui.shortcuts_context`) and acts only by focusing or clicking elements the page
already holds; it ignores keys with modifiers, while typing and while a dialog
is open. The palette's `commands` (from `ui.palette_context`) are URLs or names
of commands `palette.js` knows (`theme`, `shortcuts`, `logout`). Recently viewed
objects live in `localStorage` (key `kora.recent.<site>.<user pk>`, built by
`ui.storage_key`), written by `recent.js` from the `data-kora-recent` marker of
change pages. See ADR 0015 and [Keyboard](keyboard.md).

## 8g. Custom widgets (`dashboard/custom.py`)

`register` validates a `KpiWidget`, `DistributionWidget` or `ListWidget`
subclass and stores it by key. `DashboardRequest.layout()` adds
`custom.allowed_specs(request, visible)`: registered widgets whose `models` are
all visible and whose `has_permission(request)` is true, as `WidgetSpec`s with a
`key` (id `custom.<key>`). The widget endpoint finds them in that layout and
calls `Widget.payload`, which formats and validates the developer's values,
cached per user. See ADR 0016 and [Dashboard](dashboard.md).

## 8h. Language switcher (`ui.languages_context`)

With `LocaleMiddleware` and a project `LANGUAGES` of two or more entries, the
user menu gets a form posting to `kora_language`, Django's `set_language` behind
`admin_site.admin_view`. Language names come from `get_language_info` (their own
name), the label of `LANGUAGES` otherwise. See [Configuration](configuration.md#languages).

## 9. Security model

* Every Kora view is registered through `admin_site.admin_view(...)` (staff login,
  CSRF, `never_cache`).
* `permissions.visible_model_admins(request)` is the **single** source of truth:
  `has_module_permission` + `has_view_permission` per model. Dashboard, palette,
  search and widget endpoints all go through it; widget ids encode a model label
  that is re-checked on every request (an id is not a capability).
* GET parameters are parsed with explicit whitelists (`range ∈ {7,30,90}`,
  `q` length 2 to 100, `page` ≤ 20…). Result counts are capped.
* No `mark_safe`/`|safe` on data; JSON passed with `json_script`; CSV cells
  starting with `= + - @ \t \r` are prefixed with `'` (formula injection);
  Excel text cells are inline strings, never formulas.

## 10. Front-end

Vanilla ES modules bundled by esbuild, Tailwind v4 for Kora's own partials plus a
hand-written layer that restyles Django's admin DOM, figures drawn without a chart
library (HTML columns, SVG ring and area; ADR 0011). Built
artefacts committed in `src/kora/static/kora/` and shipped in the wheel. Budget
< 200 KB per page (CSS, JS, icon sprite and font of the dashboard page) enforced by
the test suite; the
`assets` nox session checks that the committed build matches the sources. See ADR
0004 and 0005.

Theme context: `kora/ui.py` builds the `kora` template context (brand, logo URL,
accent, the design tokens of both themes computed by `kora/design.py` from the
accent (ADR 0010, ADR 0011), the icon sprite URL, version) from `KoraSettings`. Front-end
modules (`frontend/src/js/`): `theme.js` (blocking, applies the design tokens and the
persisted sidebar state before first paint), `sidebar.js` (collapse, off-canvas on
mobile, filter), `messages.js` (dismissible toasts). Motion is disabled under
`prefers-reduced-motion`. Every user-visible string comes from Python or the
templates (`kora/locale/{en,fr}`); the scripts carry none.

## 11. Failure isolation summary

| Where | Failure | Fallback |
|---|---|---|
| Settings | invalid key/value | default value + system check warning/error |
| Introspection | exception for one model | model gets an empty profile; Kora skips widgets for it |
| Augmentation | exception for a model/feature | original admin kept / feature dropped |
| Counting | catalog query fails | real `count()` |
| Widget endpoint | query error | JSON `{"error": ...}` → error state in the card; page still renders |
| Kora Doctor | a rule or a probe raises | finding skipped and logged; the rest of the report is produced |
| Template context | `kora` key missing (other AdminSite, or `build_ui_context` failed and was logged) | templates render `{{ block.super }}`, i.e. stock Django |
