# Kora

[![PyPI](https://img.shields.io/pypi/v/django-kora)](https://pypi.org/project/django-kora/)
[![Python versions](https://img.shields.io/pypi/pyversions/django-kora)](https://pypi.org/project/django-kora/)
[![Django versions](https://img.shields.io/pypi/djversions/django-kora?label=django)](https://pypi.org/project/django-kora/)
[![CI](https://github.com/attobraprince34-sketch/kora/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/attobraprince34-sketch/kora/actions/workflows/ci.yml)
[![Docs](https://img.shields.io/badge/docs-online-blue)](https://attobraprince34-sketch.github.io/kora/)
[![License: MIT](https://img.shields.io/pypi/l/django-kora)](https://github.com/attobraprince34-sketch/kora/blob/main/LICENSE)

**A modern, fast, zero-config Django admin.** Add one line to `INSTALLED_APPS`: your
existing admin gets a new theme, a dashboard, a command palette, CSV and Excel exports
and large-table performance fixes. You keep your `ModelAdmin` classes as they are.

![Kora dashboard](https://raw.githubusercontent.com/attobraprince34-sketch/kora/main/docs/images/dashboard-light.png)

> **Status: 0.3.0, alpha.** Django 4.2 to 6.1, Python 3.10 to 3.14, SQLite, PostgreSQL,
> MySQL/MariaDB.

## Install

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

That is all: no `urls.py` change, no base class, no settings, no migration. Remove
the line and you are back to the stock admin.

## What you get

| | |
|---|---|
| **Theme** | One calm design in light and dark on Django's own toggle: icon rail sidebar, a login page with a mascot, your logo and an accent colour every other colour derives from. WCAG 2.2 AA contrast for any accent. |
| **Dashboard** | KPI cards with trends, the period's activity, distribution rings, a top list and recent actions, chosen automatically from your models. Lazy, cached, permission-scoped. You add your own widgets in a few lines of Python. |
| **Command palette** | `Ctrl+K` / `⌘K`: jump to any page, reopen recently viewed objects, run commands (theme, log out…), search objects across every admin that declares `search_fields`. |
| **Keyboard** | `j` / `k` through list rows, `x` to select, `p` for a quick look, `n` to add, `/` to search, `Ctrl+S` to save, `?` for the list. |
| **Lists and objects** | Date filters with a "from … to …" range next to Django's shortcuts; saved views (filters, search and ordering under a name, also in `Ctrl+K`); a quick look at any row without leaving the list; and on change pages, the related objects with their count and a link to them. |
| **Images** | Models with an `ImageField` get a thumbnail column in their lists, a preview on their forms (also in inlines, and before saving a new image) and in the quick look. No resizing, no dependency; give a lighter URL with `kora_image_url`. |
| **CSV and Excel export** | "Export as CSV" (streamed) and "Export as Excel" (a real `.xlsx` with typed cells, bold frozen header and filters, no dependency) on every change list, with its columns. |
| **Kora Doctor** | `manage.py kora_doctor` (and a page for superusers) audits every admin: missing indexes, columns that query for every row, slow searches, unsearchable models. Each problem comes with the code that fixes it. |
| **Large tables** | No `COUNT(*)` on big unfiltered lists (database estimates), relations joined automatically (no N+1), autocomplete instead of 100,000-option `<select>`s, in forms and inlines. On the demo, a form with a 20,000-customer foreign key renders in 40 ms instead of 2 s ([benchmarks](https://attobraprince34-sketch.github.io/kora/benchmarks/)). |
| **Safe by default** | Every endpoint behind `admin_view` and your permissions, row filters of `get_queryset` honoured, strict-CSP compatible (no inline script or style). If Kora fails, the stock admin keeps working. |
| **Languages** | English, French, Spanish, Portuguese and German, chosen from the user menu. |

| Dark theme | Command palette |
|---|---|
| ![Dark theme](https://raw.githubusercontent.com/attobraprince34-sketch/kora/main/docs/images/dashboard-dark.png) | ![Command palette](https://raw.githubusercontent.com/attobraprince34-sketch/kora/main/docs/images/command-palette.png) |

## Optional settings

```python
KORA = {
    "brand": "Acme back office",
    "accent": "#0f766e",
    "logo": "img/logo.svg",  # a static file
    "disabled_features": ["csv_export"],
}
```

Per admin: `kora_enabled = False`, `kora_disabled_features`, `kora_dashboard`,
`kora_date_field`, `kora_kpi_sum`. See the
[configuration guide](https://attobraprince34-sketch.github.io/kora/configuration/).

## Try the demo

```bash
git clone https://github.com/attobraprince34-sketch/kora.git && cd kora
pip install -e . && cd example_project
python manage.py migrate
python manage.py seed_demo          # 100,000 orders, about 30 seconds
python manage.py createsuperuser
python manage.py runserver          # http://127.0.0.1:8000/admin/
```

## How it compares

An honest summary, based on each project's documentation as of December 2026. They
are mature projects with features Kora does not have; corrections are welcome.

| | Kora | django-jazzmin | django-unfold | django-grappelli | django-admin-interface |
|---|---|---|---|---|---|
| Setup | one line in `INSTALLED_APPS` | `INSTALLED_APPS` + optional settings dict | `INSTALLED_APPS` + admins inherit Unfold's classes | `INSTALLED_APPS` + `urls.py` entry | `INSTALLED_APPS` + migrations |
| Your `ModelAdmin` classes | unchanged | unchanged | changed (new base classes) | unchanged | unchanged |
| Dashboard | automatic, from your models | stock index, restyled | built from your own code | configured dashboard module | no |
| Automatic large-table optimisations | estimated counts, joins, FK autocomplete | no (Django's manual options) | no (Django's manual options) | no (per-field autocomplete lookups) | no (Django's manual options) |
| Customisation depth | settings and admin attributes | settings and UI customiser | extensive (components, filters, actions) | extensive | theme editor in the admin |
| Runtime dependencies | Django only | Django only | Django only | Django only | Django + extra packages |

Kora's choice is to improve the admin you already have rather than to replace it:
choose a heavier toolkit if you want to redesign the admin itself.

## Documentation

* [Configuration](https://attobraprince34-sketch.github.io/kora/configuration/) · [Performance](https://attobraprince34-sketch.github.io/kora/performance/) ·
  [Benchmarks](https://attobraprince34-sketch.github.io/kora/benchmarks/) ·
  [Architecture](https://attobraprince34-sketch.github.io/kora/architecture/) · [Decisions (ADRs)](https://attobraprince34-sketch.github.io/kora/adr/0001-augmentation-by-dynamic-subclass/) ·
  [Development](https://attobraprince34-sketch.github.io/kora/development/) · [Changelog](https://attobraprince34-sketch.github.io/kora/changelog/)
* Online: <https://attobraprince34-sketch.github.io/kora/> · build it locally with
  `nox -s docs` (MkDocs Material, output in `site/`).

## License

MIT. Bundles the Outfit font (SIL Open Font License) and Lucide icons (ISC).
