"""Search the rows of a foreign key's related model for the autocomplete widget.

Same contract and permission model as Django's ``AutocompleteJsonView``, but
searching the fields found by introspection when the related admin has no
``search_fields`` (ADR 0006).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Final

from django.apps import apps
from django.contrib.auth import get_permission_codename
from django.core.exceptions import FieldDoesNotExist, PermissionDenied
from django.db.models import Q

from kora import compat
from kora.introspection import get_profile

if TYPE_CHECKING:
    from django.contrib.admin import AdminSite, ModelAdmin
    from django.db.models import ForeignKey, Model, QuerySet
    from django.http import HttpRequest

PAGE_SIZE: Final = 20
MAX_PK_DIGITS: Final = 18


@dataclass(frozen=True)
class FkSearchQuery:
    """Validated request parameters."""

    app_label: str
    model_name: str
    field_name: str
    term: str
    page: int


@dataclass(frozen=True)
class FkSearchResult:
    """One page of ``(value, label)`` pairs."""

    results: tuple[tuple[str, str], ...]
    more: bool


def _source_field(query: FkSearchQuery) -> tuple[type[Model], ForeignKey[Any, Any]]:
    try:
        model = apps.get_model(query.app_label, query.model_name)
        field = model._meta.get_field(query.field_name)
    except (LookupError, FieldDoesNotExist) as exc:
        raise PermissionDenied from exc
    if not (field.many_to_one or field.one_to_one) or not field.concrete:
        raise PermissionDenied
    return model, field


def _can_edit(
    request: HttpRequest, source_admin: ModelAdmin[Any] | None, source: type[Model]
) -> bool:
    """Whether the user may fill the foreign key: add or change permission on ``source``.

    An unregistered model is edited through an inline: its model permissions apply,
    as in Django's ``InlineModelAdmin``.
    """
    if source_admin is not None:
        return source_admin.has_add_permission(request) or source_admin.has_change_permission(
            request
        )
    opts = source._meta
    return any(
        request.user.has_perm(f"{opts.app_label}.{get_permission_codename(action, opts)}")
        for action in ("add", "change")
    )


def _check_access(
    request: HttpRequest, site: AdminSite, source: type[Model], field: ForeignKey[Any, Any]
) -> ModelAdmin[Any]:
    """Return the related admin, or raise ``PermissionDenied``."""
    registry = compat.get_registry(site)
    if not _can_edit(request, registry.get(source), source):
        raise PermissionDenied
    related_admin = registry.get(field.remote_field.model)
    if related_admin is None or not related_admin.has_view_permission(request):
        raise PermissionDenied
    to_field = field.remote_field.field_name
    if to_field is None or not related_admin.to_field_allowed(request, to_field):
        raise PermissionDenied
    return related_admin


def _filter_term(queryset: QuerySet[Any], term: str) -> QuerySet[Any]:
    if not term:
        return queryset
    condition = Q()
    model: type[Model] = queryset.model
    for name in get_profile(model).searchable_fields:
        condition |= Q(**{f"{name}__icontains": term})
    pk = model._meta.pk
    if (
        term.isdigit()
        and len(term) <= MAX_PK_DIGITS
        and pk is not None
        and pk.get_internal_type()
        in {
            "AutoField",
            "BigAutoField",
            "SmallAutoField",
            "IntegerField",
            "BigIntegerField",
        }
    ):
        condition |= Q(pk=int(term))
    return queryset.filter(condition) if condition else queryset.none()


def search_related(request: HttpRequest, site: AdminSite, query: FkSearchQuery) -> FkSearchResult:
    """Return one page of candidates for the foreign key described by ``query``.

    Raises ``PermissionDenied`` if the field is not a foreign key of a model the user
    can add or change, or if the user cannot view the related model.
    """
    source, field = _source_field(query)
    related_admin = _check_access(request, site, source, field)
    queryset = related_admin.get_queryset(request).complex_filter(field.get_limit_choices_to())
    queryset = _filter_term(queryset, query.term)
    if not queryset.ordered:
        queryset = queryset.order_by("pk")
    start = (query.page - 1) * PAGE_SIZE
    rows = list(queryset[start : start + PAGE_SIZE + 1])
    attname = field.target_field.attname
    results = tuple((str(getattr(row, attname)), str(row)) for row in rows[:PAGE_SIZE])
    return FkSearchResult(results, more=len(rows) > PAGE_SIZE)
