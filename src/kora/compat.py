"""The only module allowed to know about Django versions and private Django APIs.

Every other Kora module must go through the helpers defined here, so that a change
in Django is handled in one place.
"""

from __future__ import annotations

from types import MappingProxyType
from typing import TYPE_CHECKING, Any, Final, cast

import django

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from django.contrib.admin import AdminSite, ModelAdmin
    from django.db.models import Field, Model, QuerySet
    from django.http import HttpRequest

DJANGO_VERSION: Final[tuple[int, int]] = (django.VERSION[0], django.VERSION[1])


def get_registry(site: AdminSite) -> Mapping[type[Model], ModelAdmin[Any]]:
    """Return a read-only view of the models registered on ``site``.

    ``AdminSite._registry`` is a private API; this is the only place reading it.
    """
    return MappingProxyType(site._registry)


def replace_registered_admin(
    site: AdminSite, model: type[Model], model_admin: ModelAdmin[Any]
) -> None:
    """Replace the admin instance registered for ``model`` on ``site``.

    Raises ``KeyError`` if ``model`` is not registered: Kora only replaces, it
    never registers models on its own.
    """
    if model not in site._registry:
        raise KeyError(model)
    site._registry[model] = model_admin


def legacy_index_together(model: type[Model]) -> tuple[tuple[str, ...], ...]:
    """``Meta.index_together`` of ``model``: removed in Django 5.1, empty there."""
    value = getattr(model._meta, "index_together", None) or ()
    return tuple(tuple(names) for names in value)


def default_field_list_filter(field: Field[Any, Any]) -> type | None:
    """Return the filter class Django picks for a bare ``list_filter`` name on ``field``.

    Reads ``FieldListFilter._field_list_filters`` (private API), which also holds
    the filters a project registered with ``FieldListFilter.register``.
    """
    from django.contrib.admin.filters import FieldListFilter  # noqa: PLC0415 - loads the admin app

    for test, list_filter_class in FieldListFilter._field_list_filters:  # type: ignore[attr-defined]  # private, untyped
        if test(field):
            return cast("type", list_filter_class)
    return None


def last_value(value: object) -> object:
    """Return a filter parameter's value: a list since Django 5.0, a string before."""
    if isinstance(value, list):
        return value[-1] if value else None
    return value


def queryset_is_unfiltered(queryset: QuerySet[Any]) -> bool:
    """Whether ``queryset`` returns every row of its table exactly once.

    Reads ``Query`` internals (private API): no ``WHERE``, ``DISTINCT``, slicing,
    ``GROUP BY`` nor set operation (``union``...).
    """
    query = queryset.query
    return (
        not query.where
        and not query.distinct
        and query.low_mark == 0
        and query.high_mark is None
        and query.group_by is None
        and query.combinator is None
    )


# Admin actions. Django 6.1 adds ``action_location`` to ``get_actions`` and
# ``get_action`` (and warns when an override lacks it); before, there is no
# location and actions are plain tuples.
ACTIONS_HAVE_LOCATION: Final = DJANGO_VERSION >= (6, 1)


def default_action_location() -> object:
    """Django's default location (the change list), or ``None`` before 6.1."""
    if not ACTIONS_HAVE_LOCATION:
        return None
    from django.contrib.admin import ActionLocation  # noqa: PLC0415 - Django >= 6.1 only

    return ActionLocation.CHANGE_LIST


def parent_actions(parent: object, request: HttpRequest, location: object) -> dict[str, Any]:
    """Call ``parent.get_actions`` (``parent`` is a ``super()`` proxy) for ``location``."""
    get_actions: Callable[..., dict[str, Any]] = cast("Any", parent).get_actions
    if location is None:
        return get_actions(request)
    return get_actions(request, action_location=location)


def build_action(
    model_admin: ModelAdmin[Any], func: Callable[..., Any], location: object
) -> object | None:
    """Return Django's representation of the action ``func`` for ``location``, or ``None``."""
    get_action: Callable[..., object | None] = model_admin.get_action
    if location is None:
        return get_action(func)
    return get_action(func, location)
