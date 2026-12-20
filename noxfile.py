"""Test matrix: Django x Python x database. Run ``nox -l`` to list the sessions."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

import nox

nox.options.default_venv_backend = "uv|virtualenv"
nox.options.reuse_existing_virtualenvs = True
nox.options.sessions = ["lint", "typecheck", "tests"]

PYPROJECT = nox.project.load_toml("pyproject.toml")
ROOT = Path(__file__).parent

# Python versions supported by each Django release (ADR 0007).
# 5.0 and 5.1 are end of life: tested on a single Python version, best effort.
DJANGO_PYTHONS: dict[str, list[str]] = {
    "4.2": ["3.10", "3.11", "3.12"],
    "5.0": ["3.12"],
    "5.1": ["3.13"],
    "5.2": ["3.10", "3.11", "3.12", "3.13", "3.14"],
    "6.0": ["3.12", "3.13", "3.14"],
    "6.1": ["3.12", "3.13", "3.14"],
}
MATRIX = [(python, django) for django, pythons in DJANGO_PYTHONS.items() for python in pythons]

# Real PostgreSQL / MySQL runs: oldest and newest supported Django.
DB_MATRIX = [
    (python, django, db)
    for python, django in [("3.12", "4.2"), ("3.14", "6.1")]
    for db in ["postgres", "mysql"]
]


def _install(session: nox.Session, django: str, *groups: str) -> None:
    requirements = [
        req for group in groups for req in nox.project.dependency_groups(PYPROJECT, group)
    ]
    session.install("-e", ".", *requirements, f"Django~={django}.0")


@nox.session
@nox.parametrize(("python", "django"), MATRIX, ids=[f"py{p}-dj{d}" for p, d in MATRIX])
def tests(session: nox.Session, django: str) -> None:
    """Run the test suite on SQLite."""
    _install(session, django, "test")
    session.run("pytest", "--cov", *session.posargs, env={"KORA_TEST_DB": "sqlite"})


@nox.session
@nox.parametrize(
    ("python", "django", "db"), DB_MATRIX, ids=[f"py{p}-dj{d}-{db}" for p, d, db in DB_MATRIX]
)
def tests_db(session: nox.Session, django: str, db: str) -> None:
    """Run the test suite on a real PostgreSQL or MySQL server (see docker-compose.yml)."""
    _install(session, django, "test", db)
    session.run("pytest", "--cov", *session.posargs, env={"KORA_TEST_DB": db})


@nox.session(python="3.13")
def lint(session: nox.Session) -> None:
    """Ruff lint and format check."""
    session.install(*nox.project.dependency_groups(PYPROJECT, "lint"))
    session.run("ruff", "check", ".")
    session.run("ruff", "format", "--check", ".")


@nox.session(python="3.13")
def typecheck(session: nox.Session) -> None:
    """mypy --strict against the latest Django."""
    _install(session, "6.1", "lint", "test", "e2e")
    session.run("mypy")


@nox.session(python=False)
def assets(session: nox.Session) -> None:
    """Rebuild the front-end and fail if the committed assets are stale (needs Node.js)."""
    session.run("npm", "ci", "--prefix", "frontend", external=True)
    session.run("npm", "run", "build", "--prefix", "frontend", external=True)
    status = session.run(
        "git", "status", "--porcelain", "--", "src/kora/static", external=True, silent=True
    )
    if status:
        session.error(f"Committed assets differ from a fresh build:\n{status}")


@nox.session(python="3.13")
def e2e(session: nox.Session) -> None:
    """Playwright smoke tests on a live server. ``KORA_E2E_CHANNEL=msedge``: use Edge."""
    _install(session, "6.1", "test", "e2e")
    if not os.environ.get("KORA_E2E_CHANNEL"):
        session.run("playwright", "install", "--with-deps", "chromium")
    session.run(
        "pytest",
        "tests/e2e",
        *session.posargs,
        env={"KORA_TEST_DB": "sqlite-file", "KORA_E2E": "1"},
    )


@nox.session(python="3.13")
def example(session: nox.Session) -> None:
    """Run the demo project's smoke tests on the built wheel (proves what the wheel ships)."""
    dist = Path(session.create_tmp()) / "wheel"
    shutil.rmtree(dist, ignore_errors=True)
    session.install("build")
    session.run("python", "-m", "build", "--wheel", "--outdir", str(dist))
    (wheel,) = dist.glob("django_kora-*.whl")
    requirements = nox.project.dependency_groups(PYPROJECT, "test")
    session.install(
        "--reinstall-package", "django-kora", str(wheel), *requirements, "Django~=6.1.0"
    )
    with session.chdir(ROOT / "example_project"):
        session.run("pytest", *session.posargs, env={"KORA_EXAMPLE_WHEEL": "1"})


@nox.session(python="3.13")
def docs(session: nox.Session) -> None:
    """Build the documentation site (MkDocs Material) into ``site/``, warnings as errors."""
    session.install(*nox.project.dependency_groups(PYPROJECT, "docs"))
    session.run("mkdocs", "build", "--strict")


LOCALES = ["en", "fr", "es", "pt", "de"]


@nox.session(python="3.13")
def i18n(session: nox.Session) -> None:
    """Regenerate the catalogs (needs GNU gettext). ``-- --check``: fail if a ``.po`` is stale."""
    _install(session, "6.1")
    env = {"DJANGO_SETTINGS_MODULE": "tests.settings", "PYTHONPATH": str(ROOT)}
    locales = [arg for code in LOCALES for arg in ("-l", code)]
    with session.chdir(ROOT / "src" / "kora"):
        session.run(
            "django-admin",
            "makemessages",
            *locales,
            "--extension=html,py",
            "--add-location=file",
            "--no-obsolete",
            env=env,
        )
        if "--check" not in session.posargs:
            session.run("django-admin", "compilemessages", env=env)
    if "--check" in session.posargs:
        diff = session.run(
            "git",
            "diff",
            "--stat",
            "--ignore-matching-lines=POT-Creation-Date",
            "--",
            "src/kora/locale",
            external=True,
            silent=True,
        )
        if diff:
            session.error(f"Translation catalogs are stale, run `nox -s i18n`:\n{diff}")


@nox.session(python="3.13")
def build(session: nox.Session) -> None:
    """Build the sdist and wheel, check metadata and wheel contents."""
    shutil.rmtree(ROOT / "dist", ignore_errors=True)  # stale artefacts of older versions
    session.install("build", "twine")
    session.run("python", "-m", "build", "--outdir", "dist")
    session.run("twine", "check", "--strict", "dist/*")
    session.run("python", "scripts/check_wheel.py", "dist")
