# Getting started

## Requirements

Django 4.2 to 6.1 and Python 3.10 to 3.14, on SQLite, PostgreSQL or MySQL/MariaDB.
Kora has no other runtime dependency and ships its compiled CSS and JavaScript: no
Node.js, no CDN.

## Install in your project

```bash
pip install django-kora
```

```python
# settings.py
INSTALLED_APPS = [
    "kora",  # must come before django.contrib.admin
    "django.contrib.admin",
    "django.contrib.auth",
    # ...
]
```

Reload the admin. `python manage.py check` reports Kora's problems, if any, as
`kora.*` system checks (see [Configuration](configuration.md#system-checks)).

On PostgreSQL and MySQL, large change lists use the database's row estimates;
keep table statistics fresh (autovacuum / `ANALYZE TABLE`) as usual.

## Try the demo project

The repository contains `example_project/`, a small shop (categories, customers,
products, orders with lines) whose `admin.py` is plain Django.

```bash
git clone https://github.com/attobraprince34-sketch/kora.git
cd kora
pip install -e .
cd example_project
python manage.py migrate
python manage.py seed_demo          # 100,000 orders, deterministic
python manage.py createsuperuser
python manage.py runserver
```

Open <http://127.0.0.1:8000/admin/>. `seed_demo` accepts `--orders`, `--customers`,
`--products`, `--seed` and `--reset`. The admin follows the browser's language (English, French, Spanish, Portuguese or
German), and the user menu switches it.

To see estimated counts on large lists, run the demo on PostgreSQL: start the
repository's `docker compose up -d` and set `DEMO_DB=postgres`.

## Opt out

* One admin: `kora_enabled = False`.
* One feature for one admin: `kora_disabled_features = ["csv_export"]`.
* One feature everywhere: `KORA = {"disabled_features": ["csv_export"]}`.
* Everything: remove `"kora"` from `INSTALLED_APPS`.
