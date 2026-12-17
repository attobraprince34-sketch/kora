# Configuration

Kora works without any configuration. Everything below is optional.

## Project settings: `KORA`

```python
# settings.py
KORA = {
    "brand": "My project",  # default: admin.site.site_header
    "logo": "img/logo.svg",  # static path, default: none
    "accent": "#4f46e5",  # accent colour, #rgb or #rrggbb
    "dashboard": True,  # replace the admin index with the dashboard
    "command_palette": True,  # Ctrl+K / Cmd+K palette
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
| `accent` | `"#rgb"` / `"#rrggbb"` | `"#4f46e5"` | Accent colour. The default (indigo 600) meets WCAG AA with white text. |
| `dashboard` | `bool` | `True` | Enable the dashboard on the admin index. |
| `command_palette` | `bool` | `True` | Enable the command palette. |
| `estimated_count_threshold` | `int ≥ 0` | `100000` | Above this many rows, unfiltered change lists use an estimated count. |
| `fk_autocomplete_threshold` | `int ≥ 0` | `500` | Above this many related rows, a foreign key is rendered as an autocomplete. |
| `dashboard_cache_ttl` | `int ≥ 0` | `300` | Cache duration of dashboard aggregations, in seconds. `0` disables the cache. |
| `disabled_features` | list of `str` | `[]` | Feature keys disabled for every model: `smart_list_display`, `select_related`, `estimated_count`, `fk_autocomplete` (`csv_export` in a later phase). |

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
```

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

Silence a check with Django's `SILENCED_SYSTEM_CHECKS`, e.g. `["kora.W003"]`.
