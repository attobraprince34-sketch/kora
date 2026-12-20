# Kora

**A modern, fast, zero-config Django admin.** Add `"kora"` to `INSTALLED_APPS`, before
`django.contrib.admin`: your existing admin gets a new theme, a dashboard, a command
palette, CSV and Excel exports and large-table performance fixes. Your `ModelAdmin` classes,
URLs and templates stay as they are.

![Kora dashboard](images/dashboard-light.png)

## In one minute

```bash
pip install django-kora
```

```python
INSTALLED_APPS = [
    "kora",  # before django.contrib.admin
    "django.contrib.admin",
    # ...
]
```

No `urls.py` change, no base class, no setting, no migration.

## Features

* **Theme**: light and dark, collapsible sidebar with a filter, mobile layout, your
  brand, logo and accent colour, WCAG 2.2 AA contrast whatever the accent.
* **Dashboard**: KPI cards, activity curve, donuts, top list and recent actions,
  chosen from your models, loaded lazily and only for what each user may see.
  You can add your own widgets. See [Dashboard](dashboard.md).
* **Command palette** (`Ctrl+K` / `⌘K`): every page, plus object search in the
  admins that declare `search_fields`, recently viewed objects and commands.
* **Keyboard**: `j` / `k` through rows, `x`, `p`, `n`, `/`, `Ctrl+S` and `?`.
  See [Keyboard](keyboard.md).
* **CSV and Excel exports**: two actions on every change list; the `.xlsx` keeps
  numbers and dates typed, with no dependency.
* **Large tables**: estimated counts, automatic joins, autocomplete widgets for big
  foreign keys (forms and inlines): a form with 20,000 customers renders in 40 ms
  instead of 2 s. See [Performance](performance.md) and [Benchmarks](benchmarks.md).
* **Safe**: Django's permissions and `get_queryset` everywhere, strict-CSP friendly,
  and the stock admin keeps working if Kora fails.
* **English, French, Spanish, Portuguese and German**, chosen from the user menu. See [Languages](configuration.md#languages).

| Dark theme | Command palette |
|---|---|
| ![Dark theme](images/dashboard-dark.png) | ![Command palette](images/command-palette.png) |

Next: [Getting started](getting-started.md) · [Configuration](configuration.md).
