"""Relation paths used by ``list_display`` entries. Pure: no database access."""

from __future__ import annotations

from typing import TYPE_CHECKING

from django.core.exceptions import FieldDoesNotExist
from django.db.models.constants import LOOKUP_SEP

if TYPE_CHECKING:
    from collections.abc import Iterable

    from django.db.models import Model


def _forward_single(model: type[Model], name: str) -> type[Model] | None:
    """Return the target of a forward FK/one-to-one named ``name``, else ``None``."""
    try:
        field = model._meta.get_field(name)
    except FieldDoesNotExist:
        return None
    if not field.concrete or not (field.many_to_one or field.one_to_one):
        return None  # reverse relations, many-to-many, plain columns
    if name != field.name:
        return None  # "customer_id": the raw id needs no join
    related = field.related_model
    return related if isinstance(related, type) else None


def relation_path(model: type[Model], name: str) -> str | None:
    """Longest chain of forward FK/one-to-one hops at the start of ``name``.

    ``"customer"`` -> ``"customer"``, ``"order__customer__email"`` ->
    ``"order__customer"``, ``"total"`` -> ``None``, ``"customer_id"`` -> ``None``
    (the raw id needs no join).
    """
    hops: list[str] = []
    current = model
    for part in name.split(LOOKUP_SEP):
        target = _forward_single(current, part)
        if target is None:
            break
        hops.append(part)
        current = target
    return LOOKUP_SEP.join(hops) or None


def select_related_paths(model: type[Model], names: Iterable[object]) -> tuple[str, ...]:
    """Relation paths to pass to ``select_related`` for the given ``list_display``.

    Non-string entries (callables) are ignored: their accesses cannot be known.
    The result is deduplicated, in first-seen order.
    """
    paths: dict[str, None] = {}
    for name in names:
        if isinstance(name, str) and (path := relation_path(model, name)):
            paths[path] = None
    return tuple(paths)
