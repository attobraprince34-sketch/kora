"""HTTP views. Thin: validate parameters, call a service, serialise the result."""

from __future__ import annotations

import logging
import re
from typing import TYPE_CHECKING, Final

from django.core.exceptions import BadRequest
from django.http import Http404, JsonResponse
from django.utils.translation import gettext

from kora.conf import get_settings
from kora.dashboard import DEFAULT_RANGE, RANGES, widget_payload
from kora.search import FkSearchQuery, search_related

if TYPE_CHECKING:
    from django.contrib.admin import AdminSite
    from django.http import HttpRequest

logger = logging.getLogger("kora")

_IDENTIFIER: Final = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,99}")
_WIDGET_ID: Final = re.compile(r"[a-z0-9_]{1,100}(?:\.[a-z0-9_]{1,100}){0,3}")
_WIDGET_PARAMETERS: Final = frozenset({"range"})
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


def _widget_range(request: HttpRequest) -> int:
    if set(request.GET) - _WIDGET_PARAMETERS:
        message = "Unknown parameter."
        raise BadRequest(message)
    value = request.GET.get("range", str(DEFAULT_RANGE))
    if not value.isdigit() or int(value) not in RANGES:
        message = "Invalid range."
        raise BadRequest(message)
    return int(value)


def dashboard_widget(request: HttpRequest, widget_id: str, *, site: AdminSite) -> JsonResponse:
    """Serve the data of one dashboard widget (404 unless the user's dashboard has it)."""
    if not _WIDGET_ID.fullmatch(widget_id):
        raise Http404
    days = _widget_range(request)
    try:
        payload = widget_payload(request, site, get_settings(), widget_id, days)
    except Http404:
        raise
    except Exception:
        logger.exception("Kora could not compute dashboard widget %s.", widget_id)
        return JsonResponse({"error": gettext("This widget could not be loaded.")}, status=500)
    return JsonResponse(payload)
