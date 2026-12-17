# Kora

> A modern, fast and zero-config skin and toolkit for the Django admin.

**Status: under development (pre-0.1.0).** Nothing is published on PyPI yet.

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

That is all: no `urls.py` change, no base class to inherit from.

See [`docs/architecture.md`](docs/architecture.md) and [`docs/plan.md`](docs/plan.md).

## Development

```bash
uv venv && uv pip install -e . --group dev
pytest                       # SQLite
KORA_TEST_DB=postgres pytest # needs the services from docker-compose.yml
nox -l                       # full matrix
nox -s e2e                   # Playwright smoke tests (KORA_E2E_CHANNEL=msedge: use Edge)
nox -s i18n                  # regenerate translations (needs GNU gettext)
```

License: MIT.
