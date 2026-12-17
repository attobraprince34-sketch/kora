"""HTTP views. Thin: validate parameters, call a service, serialise the result."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Final

from django.core.exceptions import BadRequest
from django.http import JsonResponse

from kora.search import FkSearchQuery, search_related

if TYPE_CHECKING:
    from django.contrib.admin import AdminSite
    from django.http import HttpRequest

_IDENTIFIER: Final = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,99}")
MAX_TERM_LENGTH: Final = 100
MAX_PAGE: Final = 100


def _identifier(request: HttpRequest, name: str) -> str:
    value = request.GET.get(name, "")
    if not _IDENTIFIER.fullmatch(value):
        message = f"Invalid parameter {name!r}."
        raise BadRequest(message)
    return value


def _fk_search_query(request: HttpRequest) -> FkSearchQuery:
    term = request.GET.get("term", "")
    page = request.GET.get("page", "1")
    if len(term) > MAX_TERM_LENGTH or not page.isdigit() or not 1 <= int(page) <= MAX_PAGE:
        message = "Invalid search parameters."
        raise BadRequest(message)
    return FkSearchQuery(
        app_label=_identifier(request, "app_label"),
        model_name=_identifier(request, "model_name"),
        field_name=_identifier(request, "field_name"),
        term=term.strip(),
        page=int(page),
    )


def fk_search(request: HttpRequest, *, site: AdminSite) -> JsonResponse:
    """Autocomplete endpoint for large foreign keys (Django's autocomplete contract)."""
    result = search_related(request, site, _fk_search_query(request))
    return JsonResponse(
        {
            "results": [{"id": value, "text": label} for value, label in result.results],
            "pagination": {"more": result.more},
        }
    )
