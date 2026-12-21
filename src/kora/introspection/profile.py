"""``ModelProfile``: what Kora knows about a model, derived without any SQL query."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from functools import cache
from typing import TYPE_CHECKING

from kora.introspection import heuristics

if TYPE_CHECKING:
    from django.db.models import Model

    from kora.introspection.heuristics import DateFieldInfo, ForeignKeyInfo

logger = logging.getLogger("kora")


@dataclass(frozen=True)
class ModelProfile:
    """Introspection result for one model. Immutable and cheap to share."""

    model: type[Model]
    date_field: DateFieldInfo | None = None
    choice_fields: tuple[str, ...] = ()
    boolean_fields: tuple[str, ...] = ()
    numeric_fields: tuple[str, ...] = ()
    foreign_keys: tuple[ForeignKeyInfo, ...] = ()
    searchable_fields: tuple[str, ...] = ()
    image_fields: tuple[str, ...] = ()

    @property
    def label(self) -> str:
        """``app_label.ModelName``."""
        return self.model._meta.label


def build_profile(model: type[Model], date_field: str | None = None) -> ModelProfile:
    """Introspect ``model``. Pure: no database access, may raise on broken models.

    ``date_field`` is the developer's ``kora_date_field``; when it does not name a date
    field of the model it is ignored (the system check ``kora.E002`` reports it).
    """
    fields = model._meta.concrete_fields
    chosen = heuristics.date_override(fields, date_field) if date_field else None
    return ModelProfile(
        model=model,
        date_field=chosen or heuristics.pick_date_field(fields),
        choice_fields=heuristics.choice_fields(fields),
        boolean_fields=heuristics.boolean_fields(fields),
        numeric_fields=heuristics.numeric_fields(fields),
        foreign_keys=heuristics.foreign_keys(fields),
        searchable_fields=heuristics.searchable_fields(fields),
        image_fields=heuristics.image_fields(fields),
    )


@cache
def get_profile(model: type[Model], date_field: str | None = None) -> ModelProfile:
    """Return the cached profile of ``model``; fail-safe, never raises.

    On error, logs and returns an empty profile so that Kora simply skips the
    model's smart features.
    """
    try:
        return build_profile(model, date_field)
    except Exception:
        logger.exception("Kora could not introspect %s; it is left as is.", model._meta.label)
        return ModelProfile(model=model)
