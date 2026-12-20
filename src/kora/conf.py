"""Typed, immutable Kora settings built from the optional ``KORA`` Django setting.

Parsing never raises: invalid or unknown values are reported as :class:`SettingIssue`
objects (turned into Django system check messages by :mod:`kora.checks`) and the
default value is used instead.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from functools import lru_cache
from typing import Any, Literal

from django.conf import settings
from django.core.signals import setting_changed
from django.dispatch import receiver

DEFAULT_ACCENT = "#2f5bea"
"""Night blue: calm, sits with most brands (kora.design derives every other colour)."""

_HEX_COLOR = re.compile(r"#(?:[0-9a-fA-F]{3}){1,2}")


@dataclass(frozen=True)
class KoraSettings:
    """Resolved Kora configuration. Every field is optional in ``settings.KORA``."""

    brand: str | None = None
    """Name shown in the sidebar; ``None`` means ``admin.site.site_header``."""
    logo: str | None = None
    """Static path of a logo image, e.g. ``"img/logo.svg"``."""
    accent: str = DEFAULT_ACCENT
    """Accent colour as ``#rgb`` or ``#rrggbb`` (normalised to lower case)."""
    dashboard: bool = True
    command_palette: bool = True
    doctor: bool = True
    """Kora Doctor page for superusers (the ``kora_doctor`` command always works)."""
    saved_views: bool = True
    """Saved views on change lists, kept in the browser (``localStorage``)."""
    related_objects: bool = True
    """Panel of the objects pointing to an object, on its change page."""
    quick_peek: bool = True
    """Quick look at an object from its change list row."""
    keyboard_shortcuts: bool = True
    """Single-key shortcuts (``/``, ``j``, ``k``, ``n``, ``?``...) and ``Ctrl+S`` on forms."""
    language_switcher: bool = True
    """Language menu in the user menu, when ``LocaleMiddleware`` and ``LANGUAGES`` are set."""
    estimated_count_threshold: int = 100_000
    fk_autocomplete_threshold: int = 500
    dashboard_cache_ttl: int = 300
    """Seconds."""
    disabled_features: frozenset[str] = field(default_factory=frozenset)


@dataclass(frozen=True)
class SettingIssue:
    """A problem found while parsing ``settings.KORA``."""

    level: Literal["error", "warning"]
    message: str
    key: str | None = None


class _InvalidValueError(ValueError):
    """Raised by validators; the message describes the expected value."""


def _optional_text(value: object) -> str | None:
    if value is None:
        return None
    if isinstance(value, str) and value.strip():
        return value
    raise _InvalidValueError("a non-empty string or None")


def _boolean(value: object) -> bool:
    if isinstance(value, bool):
        return value
    raise _InvalidValueError("True or False")


def _non_negative_int(value: object) -> int:
    if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
        return value
    raise _InvalidValueError("an integer greater than or equal to 0")


def _hex_color(value: object) -> str:
    if isinstance(value, str) and _HEX_COLOR.fullmatch(value):
        return value.lower()
    raise _InvalidValueError('a hexadecimal colour such as "#2563eb"')


def _feature_keys(value: object) -> frozenset[str]:
    if isinstance(value, (list, tuple, set, frozenset)) and all(
        isinstance(item, str) for item in value
    ):
        return frozenset(value)
    raise _InvalidValueError("a list of feature keys (strings)")


_VALIDATORS: Mapping[str, Callable[[object], Any]] = {
    "brand": _optional_text,
    "logo": _optional_text,
    "accent": _hex_color,
    "dashboard": _boolean,
    "command_palette": _boolean,
    "doctor": _boolean,
    "saved_views": _boolean,
    "related_objects": _boolean,
    "quick_peek": _boolean,
    "keyboard_shortcuts": _boolean,
    "language_switcher": _boolean,
    "estimated_count_threshold": _non_negative_int,
    "fk_autocomplete_threshold": _non_negative_int,
    "dashboard_cache_ttl": _non_negative_int,
    "disabled_features": _feature_keys,
}


def parse_settings(raw: object) -> tuple[KoraSettings, tuple[SettingIssue, ...]]:
    """Build :class:`KoraSettings` from the raw ``KORA`` value, never raising.

    ``None`` (setting absent) gives the defaults without any issue.
    """
    if raw is None:
        return KoraSettings(), ()
    if not isinstance(raw, Mapping):
        issue = SettingIssue("error", "KORA must be a dict; Kora uses its default settings.")
        return KoraSettings(), (issue,)

    values: dict[str, Any] = {}
    issues: list[SettingIssue] = []
    for key, value in raw.items():
        validator = _VALIDATORS.get(key) if isinstance(key, str) else None
        if validator is None:
            issues.append(
                SettingIssue("warning", f"Unknown KORA key {key!r} is ignored.", str(key))
            )
            continue
        try:
            values[key] = validator(value)
        except _InvalidValueError as exc:
            message = f"KORA[{key!r}] must be {exc}; the default value is used."
            issues.append(SettingIssue("error", message, key))
    return replace(KoraSettings(), **values), tuple(issues)


@lru_cache(maxsize=1)
def _load() -> tuple[KoraSettings, tuple[SettingIssue, ...]]:
    return parse_settings(getattr(settings, "KORA", None))


def get_settings() -> KoraSettings:
    """Return the project's Kora settings (computed once, then cached)."""
    return _load()[0]


def get_setting_issues() -> tuple[SettingIssue, ...]:
    """Return the issues found in ``settings.KORA`` (used by the system checks)."""
    return _load()[1]


@receiver(setting_changed)
def _reset_on_setting_changed(*, setting: str, **kwargs: object) -> None:
    """Invalidate the cache when ``KORA`` changes (``override_settings`` in tests)."""
    if setting == "KORA":
        _load.cache_clear()
