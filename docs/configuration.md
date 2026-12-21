# Configuration

Kora works without any configuration. Everything below is optional.

## Project settings: `KORA`

```python
# settings.py
KORA = {
    "brand": "My project",  # default: admin.site.site_header
    "logo": "img/logo.svg",  # static path, default: none
    "accent": "#2f5bea",  # accent colour, #rgb or #rrggbb
    "dashboard": True,  # replace the admin index with the dashboard
    "command_palette": True,  # Ctrl+K / Cmd+K palette
    "doctor": True,  # Kora Doctor page for superusers
    "saved_views": True,  # saved views on change lists
    "related_objects": True,  # related objects panel of change pages
    "quick_peek": True,  # quick look from change lists
    "keyboard_shortcuts": True,  # /, j, k, n, ?... and Ctrl+S
    "language_switcher": True,  # language choice in the user menu
    "estimated_count_threshold": 100_000,
    "fk_autocomplete_threshold": 500,
    "dashboard_cache_ttl": 300,  # seconds
    "disabled_features": [],  # e.g. ["csv_export"]
}
```

| Key | Type | Default | Meaning |
|---|---|---|---|
| `brand` | non-empty `str` or `None` | `None` | Name shown in the sidebar. `None` uses `admin.site.site_header`. |
| `logo` | non-empty `str` or `None` | `None` | Static file path of the logo. |
| `accent` | `"#rgb"` / `"#rrggbb"` | `"#2f5bea"` | Accent colour, any value. The default night blue is calm and suits most brands; set your brand colour to make the admin yours. Kora derives every colour of the interface from it, per theme: fills, button and link text that reach WCAG AA on every background, the sidebar and the chart series (ADR 0010, ADR 0011). |
| `dashboard` | `bool` | `True` | Enable the dashboard on the admin index. |
| `command_palette` | `bool` | `True` | Enable the command palette. |
| `doctor` | `bool` | `True` | Show the [Kora Doctor](doctor.md) page to superusers. The `kora_doctor` command works either way. |
| `saved_views` | `bool` | `True` | Show [saved views](change-lists.md#saved-views) on change lists and in the palette. They are kept in the browser. |
| `related_objects` | `bool` | `True` | Show the [related objects](change-lists.md#related-objects) panel on change pages. |
| `quick_peek` | `bool` | `True` | Show the [quick look](change-lists.md#quick-look) button on change list rows. |
| `language_switcher` | `bool` | `True` | Show the [language choice](#languages) in the user menu, when the project allows several languages. |
| `keyboard_shortcuts` | `bool` | `True` | Enable the [keyboard shortcuts](keyboard.md) (`/`, `j`, `k`, `n`, `?`… and `Ctrl S` on forms). |
| `estimated_count_threshold` | `int ≥ 0` | `100000` | Above this many rows, unfiltered change lists use an estimated count. |
| `fk_autocomplete_threshold` | `int ≥ 0` | `500` | Above this many related rows, a foreign key is rendered as an autocomplete. |
| `dashboard_cache_ttl` | `int ≥ 0` | `300` | Cache duration of dashboard aggregations, in seconds. `0` disables the cache. |
| `disabled_features` | list of `str` | `[]` | Feature keys disabled for every model: `smart_list_display`, `image_thumbnails`, `image_preview`, `select_related`, `estimated_count`, `fk_autocomplete`, `inline_fk_autocomplete`, `csv_export`, `xlsx_export`, `date_range_filter`. Disabling `fk_autocomplete` disables it in inlines too. |

Settings are read once and cached. Invalid values never raise at runtime: the
default value is used and a system check reports the problem.

## Per-admin attributes

Any `ModelAdmin` may define these attributes (all optional). They are added in
the coming phases; the contract is listed here so it stays stable.

```python
class OrderAdmin(admin.ModelAdmin):
    kora_enabled = True  # False: Kora leaves this admin untouched
    kora_date_field = "placed_at"  # reference date for the dashboard
    kora_kpi_sum = ["total"]  # sum these fields in the dashboard
    kora_dashboard = True  # force inclusion (False: exclusion)
    kora_disabled_features = ["smart_list_display"]
    kora_icon = "truck"  # sidebar icon (a Lucide name shipped in icons.svg)
    kora_image_field = "photo"  # image shown as a thumbnail (None: no thumbnail)

    def kora_image_url(self, obj):  # optional: a lighter image than the stored file
        return obj.photo_thumbnail.url if obj.photo_thumbnail else None
```

Without `kora_image_field`, Kora shows the model's first `ImageField`. It never
resizes images: a list shows the stored files at 40 × 40 pixels, loaded lazily. When
the project already has smaller versions (easy-thumbnails, sorl-thumbnail, a CDN
resizer), return their URL from `kora_image_url`; only relative and `http(s)` URLs
are used.

On change forms, every `ImageField` (of the admin and of its inlines) shows the
stored image above Django's file input, and a newly chosen image before the form
is saved. The chosen file stays in the browser (an object URL): a CSP without
`img-src blob:` only hides that preview. Fields given another widget through
`formfield_overrides` keep it, and users who may only view an object keep
Django's link to the file.

Without `kora_icon`, Kora guesses an icon from the model's name (`Order` gets a
shopping cart, `Customer` a person…). An unknown name is ignored with a warning in
the `kora` logger.

## System checks

| Id | Level | Meaning |
|---|---|---|
| `kora.W001` | Warning | `kora` is listed after `django.contrib.admin` in `INSTALLED_APPS`: Django's templates win over Kora's. |
| `kora.W002` | Warning | `django.contrib.admin` is not installed: Kora has nothing to enhance. |
| `kora.W003` | Warning | Unknown key in `KORA` (ignored). |
| `kora.W004` | Warning | `KORA["disabled_features"]` names an unknown feature. |
| `kora.W005` | Warning | A `ModelAdmin.kora_disabled_features` is not a list of known feature keys (ignored). |
| `kora.E001` | Error | `KORA` is not a dict, or a value is invalid (the default is used). |
| `kora.E002` | Error | A `ModelAdmin.kora_date_field` does not name a `DateField`/`DateTimeField` of its model (automatic detection is used). |
| `kora.E003` | Error | A `ModelAdmin.kora_kpi_sum` is not a list of numeric fields of its model (invalid names are ignored). |
| `kora.E004` | Error | A `ModelAdmin.kora_dashboard` is not `True`, `False` or `None` (ignored). |
| `kora.E005` | Error | A `ModelAdmin.kora_image_field` does not name an `ImageField` of its model (the first `ImageField` is shown). |

Silence a check with Django's `SILENCED_SYSTEM_CHECKS`, e.g. `["kora.W003"]`.

## Dashboard

The admin index shows, for the models the user can view:

* up to 4 KPI cards: total, rows over the selected period (7, 30 or 90 days)
  compared with the previous period, and a daily sparkline. Each field of
  `kora_kpi_sum` adds a card with the sum of that field;
* the main curve: new rows per day of the KPI models;
* up to 2 donuts: the first `choices` field (else the first boolean) of a model;
* a top 5 of the related objects of a foreign key;
* recent activity: everyone's admin actions for users with the
  `admin.view_logentry` permission (superusers included), otherwise only the
  user's own; in both cases only on models the user can view.

Models are chosen in this order: admins with `kora_dashboard = True`, then the
project's models, then `django.contrib` ones, alphabetically within each group.
`kora_dashboard = False` excludes a model, and so does `kora_enabled = False`.
KPI cards need a reference date (`kora_date_field` or automatic detection) unless
the model is forced with `kora_dashboard = True`.

Every aggregation runs on the admin's `get_queryset(request)`, so row-level
filtering applies. Results are cached `dashboard_cache_ttl` seconds, shared by all
users when the admins use Django's own `get_queryset`, per user otherwise. Call
`kora.dashboard.invalidate()` to drop every cached result (after a bulk import, for
instance).

You can add your own widgets: see
[Dashboard](dashboard.md).

## Command palette

`Ctrl+K` (`⌘K` on macOS) or the search button of the top bar opens the palette:

* **Pages**: the admin home, each model list and its "Add" page, exactly as in the
  sidebar (Django's own permissions);
* **Objects**: from 2 characters, a search in every model the user can view whose
  admin declares `search_fields`, using the admin's own `get_search_results` and
  `get_queryset`. At most 10 models, 5 results per model and 20 in all. Admins
  without `search_fields` are only reachable as pages.

`"command_palette": False` removes the palette and its endpoint.

## Languages

Kora's own strings are translated in English, French (`fr`), Spanish (`es`),
Portuguese (`pt`) and German (`de`), in `kora/locale`. Django's `LANGUAGE_CODE`,
`LocaleMiddleware` and `USE_I18N` decide which one is used, as for the rest of the
admin. Dates and numbers in the dashboard follow the page language.

Portuguese is one catalog, `pt`, used for `pt-br` too (Python's `gettext` falls back
from `pt_BR` to `pt`). It avoids words that differ between Portugal and Brazil, and
uses the Brazilian one where there is no common word ("senha", "salvar"). Django's
own strings still come from its `pt` or `pt_BR` catalog.

Another language falls back to English for Kora's strings. To add one, see
[Development](development.md#translations).

### Choosing the language

The user menu lists the project's languages, each in its own name ("English",
"Français"), with the current one highlighted. It appears when:

* `django.middleware.locale.LocaleMiddleware` is in `MIDDLEWARE`, so the choice
  can be honoured;
* `LANGUAGES` is set in the project's settings with at least two languages
  (Django's default list of every language is not offered).

```python
MIDDLEWARE = [
    # ...
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    # ...
]
LANGUAGES = [("en", "English"), ("fr", "Français")]
```

A choice posts to `/admin/kora/language/`, which is Django's own `set_language`
view behind `admin_site.admin_view` (staff login, CSRF): it stores the language
in Django's language cookie and comes back to the same page. Nothing to add to
`urls.py`. `KORA["language_switcher"] = False` removes the menu.

## CSV and Excel exports

Every change list gets two actions, "Export selected … as CSV" and "Export
selected … as Excel", for users with the view permission.

### CSV

The columns are those of the change list (`get_list_display`);
choices are written as labels, booleans as Yes/No, dates in ISO 8601 (local time),
HTML from display callables as plain text. Text cells starting with `= + - @`, a
tab or a carriage return are prefixed with `'` so spreadsheets do not run them as
formulas. Rows are streamed: memory stays flat on large selections.

### Excel

A real `.xlsx` workbook, written with Python's standard library (no dependency,
ADR 0017), with the same columns. Numbers, booleans, dates and times keep their
type, so the spreadsheet can sum, sort and filter them; date-times are in the
current time zone. Choices are written as labels and HTML from display callables
as plain text. Text is never read as a formula. The header row is bold and
frozen, with a filter. Values a spreadsheet would misread are written as text:
dates before March 1900 and integers of more than 15 digits. The file is built
in a temporary file on disk, so memory stays flat; it is sent once complete.

### When the actions are not added

An action is not added when the admin sets `actions = None`, customises
`get_actions`, already has an action of the same name (`kora_export_csv`,
`kora_export_xlsx`), in popups, or when its feature is disabled (`csv_export`,
`xlsx_export`).
