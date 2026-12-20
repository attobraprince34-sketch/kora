"""HTTP views. Thin: validate parameters, call a service, serialise the result."""

from __future__ import annotations

import logging
import re
from typing import TYPE_CHECKING, Final

from django.core.exceptions import BadRequest, PermissionDenied
from django.http import Http404, JsonResponse
from django.template.response import TemplateResponse
from django.utils.translation import gettext

from kora.conf import get_settings
from kora.dashboard import DEFAULT_RANGE, RANGES, widget_payload
from kora.doctor import Severity, diagnose
from kora.objects import find_object, peek, related_groups
from kora.search import MAX_TERM_LENGTH as MAX_SEARCH_LENGTH
from kora.search import (
    MIN_TERM_LENGTH,
    FkSearchQuery,
    search_objects,
    search_related,
)

if TYPE_CHECKING:
    from django.contrib.admin import AdminSite
    from django.http import HttpRequest

logger = logging.getLogger("kora")

_IDENTIFIER: Final = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,99}")
_WIDGET_ID: Final = re.compile(r"[a-z0-9_]{1,100}(?:\.[a-z0-9_]{1,100}){0,3}")
_WIDGET_PARAMETERS: Final = frozenset({"range"})
_SEARCH_PARAMETERS: Final = frozenset({"q"})
_OBJECT_PARAMETERS: Final = frozenset({"model", "id"})
_MODEL_LABEL: Final = re.compile(r"([A-Za-z_][A-Za-z0-9_]{0,99})\.([A-Za-z_][A-Za-z0-9_]{0,99})")
MAX_OBJECT_ID_LENGTH: Final = 255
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


def _search_term(request: HttpRequest) -> str:
    if set(request.GET) - _SEARCH_PARAMETERS:
        message = "Unknown parameter."
        raise BadRequest(message)
    term = request.GET.get("q", "").strip()
    if not MIN_TERM_LENGTH <= len(term) <= MAX_SEARCH_LENGTH:
        message = "Invalid search term."
        raise BadRequest(message)
    return term


def global_search(request: HttpRequest, *, site: AdminSite) -> JsonResponse:
    """Search objects for the command palette (404 when the palette is disabled)."""
    if not get_settings().command_palette:
        raise Http404
    result = search_objects(request, site, _search_term(request))
    return JsonResponse(
        {
            "results": [
                {"label": hit.label, "model": hit.model, "url": hit.url} for hit in result.hits
            ],
            "truncated": result.truncated,
        }
    )


def _object_reference(request: HttpRequest) -> tuple[str, str, str]:
    """Read ``model`` (``app_label.model_name``) and ``id`` (quoted as in admin URLs)."""
    if set(request.GET) - _OBJECT_PARAMETERS:
        message = "Unknown parameter."
        raise BadRequest(message)
    label = _MODEL_LABEL.fullmatch(request.GET.get("model", ""))
    object_id = request.GET.get("id", "")
    if label is None or not 1 <= len(object_id) <= MAX_OBJECT_ID_LENGTH:
        message = "Invalid object reference."
        raise BadRequest(message)
    return label.group(1), label.group(2), object_id


def related_objects(request: HttpRequest, *, site: AdminSite) -> JsonResponse:
    """Count the objects pointing to one object, per relation the user may see."""
    if not get_settings().related_objects:
        raise Http404
    model_admin, obj = find_object(request, site, *_object_reference(request))
    groups = related_groups(request, site, model_admin, obj)
    return JsonResponse(
        {
            "groups": [
                {"label": g.label, "count": g.count, "url": g.url, "addUrl": g.add_url}
                for g in groups
            ]
        }
    )


def quick_peek(request: HttpRequest, *, site: AdminSite) -> JsonResponse:
    """Show the fields of one object, as on its change page, in plain text."""
    if not get_settings().quick_peek:
        raise Http404
    model_admin, obj = find_object(request, site, *_object_reference(request))
    result = peek(request, site, model_admin, obj)
    return JsonResponse(
        {
            "title": result.title,
            "url": result.url,
            "fields": [{"label": f.label, "value": f.value} for f in result.fields],
        }
    )


def doctor(request: HttpRequest, *, site: AdminSite) -> TemplateResponse:
    """Kora Doctor's report, for superusers: it describes every model of the site."""
    settings = get_settings()
    if not settings.doctor:
        raise Http404
    if not request.user.is_superuser:
        raise PermissionDenied
    if request.GET:
        message = "Kora Doctor takes no parameters."
        raise BadRequest(message)
    report = diagnose(site, settings, request)
    counts = [(severity, report.count(severity)) for severity in reversed(Severity)]
    context = {
        **site.each_context(request),
        "title": gettext("Kora Doctor"),
        "report": report,
        "counts": counts,
        "ailing": [admin for admin in report.admins if admin.findings],
        "healthy": [admin for admin in report.admins if not admin.findings],
    }
    return TemplateResponse(request, "kora/doctor.html", context)
