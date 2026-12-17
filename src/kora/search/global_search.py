"""Search objects across the admin for the command palette.

Only models the user can view (``permissions.visible_model_admins``) whose admin
declares ``search_fields`` are searched, through the admin's own
``get_search_results(request, get_queryset(request), term)``: the project's search
rules and row-level filtering apply. Models without ``search_fields`` are only
offered for navigation (plan Q12). Every result is checked with
``has_view_permission(request, obj)``. Results are capped per model and in total.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Final

from django.contrib.admin.utils import quote
from django.db import router, transaction
from django.urls import NoReverseMatch, reverse
from django.utils.text import capfirst

from kora.permissions import visible_model_admins

if TYPE_CHECKING:
    from django.contrib.admin import AdminSite, ModelAdmin
    from django.db.models import Model, QuerySet
    from django.http import HttpRequest

logger = logging.getLogger("kora")

MIN_TERM_LENGTH: Final = 2
MAX_TERM_LENGTH: Final = 100
PER_MODEL: Final = 5
MAX_RESULTS: Final = 20
MAX_MODELS: Final = 10
"""At most this many searchable models are queried per search (one query each)."""


@dataclass(frozen=True)
class SearchHit:
    """One object found: its label, its model and the URL of its change page."""

    label: str
    model: str
    url: str


@dataclass(frozen=True)
class SearchResult:
    """Hits in model order; ``truncated`` when a cap stopped the search."""

    hits: tuple[SearchHit, ...]
    truncated: bool


def _searchable(
    request: HttpRequest, site: AdminSite
) -> list[tuple[type[Model], ModelAdmin[Any]]]:
    return [
        (model, model_admin)
        for model, model_admin in visible_model_admins(request, site).items()
        if model_admin.get_search_fields(request)
    ]


def _matches(request: HttpRequest, model_admin: ModelAdmin[Any], term: str) -> QuerySet[Any]:
    queryset = model_admin.get_queryset(request)
    queryset, may_have_duplicates = model_admin.get_search_results(request, queryset, term)
    if may_have_duplicates:
        queryset = queryset.distinct()
    return queryset if queryset.ordered else queryset.order_by("-pk")


def _change_url(site: AdminSite, model: type[Model], obj: Model) -> str | None:
    name = f"{site.name}:{model._meta.app_label}_{model._meta.model_name}_change"
    try:
        return reverse(name, args=[quote(obj.pk)], current_app=site.name)
    except NoReverseMatch:
        return None


def _model_hits(
    request: HttpRequest,
    site: AdminSite,
    model: type[Model],
    model_admin: ModelAdmin[Any],
    term: str,
) -> tuple[list[SearchHit], bool]:
    """Hits of one model, and whether it had more than :data:`PER_MODEL`."""
    rows = list(_matches(request, model_admin, term)[: PER_MODEL + 1])
    model_name = str(capfirst(model._meta.verbose_name))
    hits = []
    for obj in rows[:PER_MODEL]:
        url = _change_url(site, model, obj)
        if url and model_admin.has_view_permission(request, obj):
            hits.append(SearchHit(str(obj), model_name, url))
    return hits, len(rows) > PER_MODEL


def search_objects(request: HttpRequest, site: AdminSite, term: str) -> SearchResult:
    """Search ``term`` (already validated) in every searchable model the user can view."""
    searchable = _searchable(request, site)
    hits: list[SearchHit] = []
    truncated = len(searchable) > MAX_MODELS
    for model, model_admin in searchable[:MAX_MODELS]:
        try:
            # A savepoint, so that a failing query cannot abort the request's transaction.
            with transaction.atomic(using=router.db_for_read(model)):
                found, more = _model_hits(request, site, model, model_admin, term)
        except Exception:
            # A broken search_fields or get_search_results must not break the palette.
            logger.exception("Kora could not search %s.", model._meta.label)
            continue
        hits += found
        truncated = truncated or more
        if len(hits) >= MAX_RESULTS:
            return SearchResult(tuple(hits[:MAX_RESULTS]), truncated=True)
    return SearchResult(tuple(hits), truncated)
