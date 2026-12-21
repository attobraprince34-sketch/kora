"""Detection rules applied to model fields.

Every function is pure: it receives field objects, never touches the database and
never mutates its input. One rule per function, each documented and unit tested.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Final

from django.db import models

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence

    Field = models.Field[Any, Any]

KNOWN_DATE_NAMES: Final = ("created_at", "created", "date_joined", "timestamp", "date")
"""Names of creation dates, by priority."""

SENSITIVE_NAME_PARTS: Final = ("password", "secret", "token", "api_key", "hash", "otp")
"""Fields whose name contains one of these are never searchable."""


class DateReason(enum.Enum):
    """Why a field was chosen as the model's reference date."""

    OVERRIDE = "override"
    AUTO_NOW_ADD = "auto_now_add"
    KNOWN_NAME = "known_name"
    FIRST_DATETIME = "first_datetime"
    FIRST_DATE = "first_date"


@dataclass(frozen=True)
class DateFieldInfo:
    """The reference date field of a model."""

    name: str
    reason: DateReason
    has_time: bool


@dataclass(frozen=True)
class ForeignKeyInfo:
    """A forward foreign key (or one-to-one) of a model."""

    name: str
    related_label: str
    nullable: bool


def is_date(field: Field) -> bool:
    """``DateField`` or ``DateTimeField`` (the latter subclasses the former)."""
    return isinstance(field, models.DateField)


def _date_info(field: Field, reason: DateReason) -> DateFieldInfo:
    return DateFieldInfo(field.name, reason, isinstance(field, models.DateTimeField))


def date_override(fields: Sequence[Field], name: str) -> DateFieldInfo | None:
    """Rule 0: the developer's ``kora_date_field``, if it names a date field."""
    for field in fields:
        if field.name == name and is_date(field):
            return _date_info(field, DateReason.OVERRIDE)
    return None


def pick_date_field(fields: Sequence[Field]) -> DateFieldInfo | None:
    """Choose the reference date: the moment a row was created.

    Priority: ``auto_now_add=True`` > known names (:data:`KNOWN_DATE_NAMES` order) >
    first ``DateTimeField`` > first ``DateField``. Fields with ``auto_now=True`` are
    modification dates and are never chosen.
    """
    candidates = [f for f in fields if is_date(f) and not getattr(f, "auto_now", False)]
    for field in candidates:
        if getattr(field, "auto_now_add", False):
            return _date_info(field, DateReason.AUTO_NOW_ADD)
    by_name = {field.name: field for field in candidates}
    for name in KNOWN_DATE_NAMES:
        if name in by_name:
            return _date_info(by_name[name], DateReason.KNOWN_NAME)
    for field in candidates:
        if isinstance(field, models.DateTimeField):
            return _date_info(field, DateReason.FIRST_DATETIME)
    if candidates:
        return _date_info(candidates[0], DateReason.FIRST_DATE)
    return None


def _is_plain(field: Field) -> bool:
    """Tell whether the field is a concrete, non-relational, non-primary-key column."""
    return field.concrete and not field.is_relation and not field.primary_key


def choice_fields(fields: Iterable[Field]) -> tuple[str, ...]:
    """Plain fields declaring ``choices`` (good candidates for distributions)."""
    return tuple(f.name for f in fields if _is_plain(f) and f.choices)


def boolean_fields(fields: Iterable[Field]) -> tuple[str, ...]:
    """``BooleanField`` columns."""
    return tuple(f.name for f in fields if _is_plain(f) and isinstance(f, models.BooleanField))


_NUMERIC_TYPES: Final = (models.IntegerField, models.DecimalField, models.FloatField)


def numeric_fields(fields: Iterable[Field]) -> tuple[str, ...]:
    """Summable numbers: integers, decimals, floats; excluding choices and keys."""
    return tuple(
        f.name for f in fields if _is_plain(f) and isinstance(f, _NUMERIC_TYPES) and not f.choices
    )


def foreign_keys(fields: Iterable[Field]) -> tuple[ForeignKeyInfo, ...]:
    """Forward ``ForeignKey``/``OneToOneField``, excluding multi-table inheritance links."""
    found = []
    for field in fields:
        if not isinstance(field, models.ForeignKey) or field.remote_field.parent_link:
            continue
        related = field.remote_field.model
        if isinstance(related, type) and issubclass(related, models.Model):
            found.append(ForeignKeyInfo(field.name, related._meta.label, field.null))
    return tuple(found)


def image_fields(fields: Iterable[Field]) -> tuple[str, ...]:
    """``ImageField`` columns, in declaration order (the first is shown by default)."""
    return tuple(f.name for f in fields if _is_plain(f) and isinstance(f, models.ImageField))


def is_sensitive(field: Field) -> bool:
    """Whether the field name suggests a secret (password, token…)."""
    name = field.name.lower()
    return any(part in name for part in SENSITIVE_NAME_PARTS)


def searchable_fields(fields: Iterable[Field]) -> tuple[str, ...]:
    """Short text columns usable for a ``icontains`` search, unique ones first.

    ``CharField`` and subclasses (``EmailField``, ``SlugField``…) only: ``TextField``
    is too expensive to scan. Choices fields and sensitive names are excluded.
    """
    eligible = [
        f for f in fields if _is_plain(f) and isinstance(f, models.CharField) and not f.choices
    ]
    eligible = [f for f in eligible if not is_sensitive(f)]
    return tuple(f.name for f in sorted(eligible, key=lambda f: not f.unique))
