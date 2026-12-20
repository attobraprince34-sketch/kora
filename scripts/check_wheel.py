"""Verify that the built wheel ships what Kora needs at runtime, and nothing else.

Usage: ``python scripts/check_wheel.py dist``
"""

from __future__ import annotations

import sys
import zipfile
from pathlib import Path

REQUIRED = {
    "kora/__init__.py",
    "kora/apps.py",
    "kora/py.typed",
    "kora/conf.py",
    "kora/templates/admin/base.html",
    "kora/templates/kora/sidebar.html",
    "kora/static/kora/kora.css",
    "kora/static/kora/kora.js",
    "kora/static/kora/kora-theme.js",
    "kora/static/kora/kora-dashboard.js",
    "kora/static/kora/icons.svg",
    "kora/static/kora/fonts/outfit-latin-wght-normal.woff2",
    "kora/static/kora/fonts/OFL-outfit.txt",
    "kora/static/kora/licenses/lucide.txt",
    "kora/templates/admin/login.html",
    "kora/templates/kora/dashboard/dashboard.html",
    "kora/templates/kora/palette.html",
    "kora/templates/kora/doctor.html",
    "kora/templates/kora/filters/date_range.html",
    "kora/templates/admin/change_form.html",
    "kora/objects/peek.py",
    "kora/dashboard/custom.py",
    "kora/xlsx.py",
    "kora/doctor/page.py",
    "kora/filters.py",
    "kora/management/commands/kora_doctor.py",
    "kora/locale/fr/LC_MESSAGES/django.mo",
    "kora/locale/fr/LC_MESSAGES/django.po",
    "kora/locale/en/LC_MESSAGES/django.mo",
    "kora/locale/es/LC_MESSAGES/django.mo",
    "kora/locale/pt/LC_MESSAGES/django.mo",
    "kora/locale/de/LC_MESSAGES/django.mo",
}
FORBIDDEN_PREFIXES = ("tests/", "frontend/", "example_project/", "docs/")


def check(wheel: Path) -> list[str]:
    """Return the list of problems found in ``wheel``."""
    with zipfile.ZipFile(wheel) as archive:
        names = set(archive.namelist())
    problems = [f"missing {name}" for name in sorted(REQUIRED - names)]
    problems += [f"unexpected {n}" for n in sorted(names) if n.startswith(FORBIDDEN_PREFIXES)]
    return problems


def main(dist: str) -> int:
    """Check the single wheel found in ``dist``."""
    wheels = sorted(Path(dist).glob("django_kora-*.whl"))
    if len(wheels) != 1:
        sys.stderr.write(f"expected exactly one wheel in {dist}, found {len(wheels)}\n")
        return 1
    problems = check(wheels[0])
    for problem in problems:
        sys.stderr.write(f"{wheels[0].name}: {problem}\n")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1]))
