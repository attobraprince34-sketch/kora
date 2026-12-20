"""Which columns lead a database index, and where a lookup path ends. No queries."""

from __future__ import annotations

from typing import TYPE_CHECKING

from django.core.exceptions import FieldDoesNotExist
from django.db import models
from django.db.models.constants import LOOKUP_SEP

from kora.compat import legacy_index_together

if TYPE_CHECKING:
    from django.db.models import Field, Model


def resolve(model: type[Model], path: str) -> tuple[type[Model], Field] | None:
    """Model and column a lookup path ends on (``"customer__city"``), else ``None``.

    Relations are followed both ways; a path ending on a relation without a column
    of its own (reverse key, many-to-many) or on an unknown name gives ``None``.
    """
    current = model
    parts = path.split(LOOKUP_SEP)
    for position, part in enumerate(parts):
        try:
            found = current._meta.get_field(part)
        except FieldDoesNotExist:
            return None
        if position == len(parts) - 1:
            if isinstance(found, models.Field) and found.concrete:
                return current, found
            return None
        related = found.related_model
        if not isinstance(related, type):
            return None
        current = related
    return None


def leading_columns(model: type[Model]) -> frozenset[str]:
    """Names of the fields that come first in at least one index of ``model``."""
    names = {
        field.name
        for field in model._meta.concrete_fields
        if field.primary_key or field.unique or getattr(field, "db_index", False)
    }
    names.update(index.fields[0].lstrip("-") for index in model._meta.indexes if index.fields)
    names.update(
        constraint.fields[0]
        for constraint in model._meta.constraints
        if isinstance(constraint, models.UniqueConstraint)
        and constraint.fields
        and constraint.condition is None
    )
    names.update(group[0] for group in model._meta.unique_together if group)
    names.update(group[0] for group in legacy_index_together(model) if group)
    return frozenset(names)


def is_indexed(model: type[Model], path: str) -> bool:
    """Whether the column a lookup path ends on leads an index (unknown paths: yes)."""
    resolved = resolve(model, path)
    if resolved is None:
        return True  # not a column Kora can judge: never report it
    target, field = resolved
    return field.name in leading_columns(target)
