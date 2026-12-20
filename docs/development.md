# Development

## Setup

```bash
uv sync                      # Python dependencies (dev group), creates .venv
npm ci --prefix frontend     # only to change the CSS / JavaScript
```

## Tests and checks

| Command | What it runs |
|---|---|
| `pytest` | the test suite on SQLite (in-memory) |
| `KORA_TEST_DB=postgres pytest` | the same on PostgreSQL (`docker compose up -d`; `mysql` too) |
| `nox -l` | lists every session |
| `nox -s lint typecheck` | ruff (lint, format) and mypy `--strict` |
| `nox -s tests` | 16 Python × Django combinations on SQLite |
| `nox -s tests_db` | oldest and newest Django on PostgreSQL and MySQL |
| `nox -s e2e` | Playwright smoke tests (`KORA_E2E_CHANNEL=msedge` to use Edge) |
| `nox -s example` | the demo project's tests, against the built wheel |
| `nox -s build` | sdist and wheel, `twine check`, wheel contents |
| `nox -s assets` | rebuilds the front end, fails if the committed build differs |
| `nox -s i18n` | regenerates the translation catalogs (needs GNU gettext); `-- --check` in CI |
| `nox -s docs` | builds this site with `mkdocs build --strict` |

Coverage must stay at or above 90 %; warnings are errors.

## Front end

Sources in `frontend/src` (vanilla JavaScript, Tailwind CSS v4), bundled by
esbuild into `src/kora/static/kora/` with `npm run build --prefix frontend`. The
build is committed and every page must stay under 200 KB (CSS, JS, icons, font). No inline script or
style: data goes through `json_script` or `<meta>` tags.

## Translations

Every user-visible string lives in Python or the templates, JavaScript included: its
strings come from the server through `json_script`. After adding one, run
`nox -s i18n` (or `django-admin makemessages` in `src/kora`), translate it in each
`src/kora/locale/<language>/LC_MESSAGES/django.po` (`fr`, `es`, `pt`, `de`) and
commit the `.po` and `.mo` files. `tests/unit/test_locale.py` fails on an empty,
fuzzy or stale entry and on placeholders that differ from the English string.

To add a language, append its code to `LOCALES` in `noxfile.py` and to `LANGUAGES`
in `tests/unit/test_locale.py`, run `nox -s i18n`, then translate the new catalog
(set its `Plural-Forms` header for the language).

## Releasing

Releases are published by `.github/workflows/publish.yml` when a tag `vX.Y.Z` is
pushed (ADR 0018):

1. Set `__version__` in `src/kora/__init__.py` and move the `[Unreleased]` notes of
   `CHANGELOG.md` under the new version.
2. Commit, push `main` and wait for CI to pass.
3. `git tag vX.Y.Z && git push origin vX.Y.Z`.

The workflow checks that the tag is the package version, runs `nox -s build`,
publishes to TestPyPI, installs that release from TestPyPI and imports it, then
publishes to PyPI. A version can be published only once: fix a broken release with
a new version.

PyPI trusts the workflow, so the repository holds no password or token. This is set
once, on <https://test.pypi.org> and <https://pypi.org>, under **Your account →
Publishing → Add a new pending publisher**: project `django-kora`, owner
`attobraprince34-sketch`, repository `kora`, workflow `publish.yml`, environment
`testpypi` (TestPyPI) or `pypi` (PyPI).

## Architecture and decisions

Start with [Architecture](architecture.md), then the [ADRs](adr/0001-augmentation-by-dynamic-subclass.md).
