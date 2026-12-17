"""Test matrix: Django x Python x database. Run ``nox -l`` to list the sessions."""

from __future__ import annotations

import nox

nox.options.default_venv_backend = "uv|virtualenv"
nox.options.reuse_existing_virtualenvs = True
nox.options.sessions = ["lint", "typecheck", "tests"]

PYPROJECT = nox.project.load_toml("pyproject.toml")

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
    _install(session, "6.1", "lint", "test")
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
def build(session: nox.Session) -> None:
    """Build the sdist and wheel, check metadata and wheel contents."""
    session.install("build", "twine")
    session.run("python", "-m", "build", "--outdir", "dist")
    session.run("twine", "check", "--strict", "dist/*")
    session.run("python", "scripts/check_wheel.py", "dist")
