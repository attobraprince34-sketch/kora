"""Find an object the way the admin's change page does, with its permissions."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from django.apps import apps
from django.contrib.admin.utils import unquote
from django.core.exceptions import PermissionDenied
from django.http import Http404

from kora import compat

if TYPE_CHECKING:
    from django.contrib.admin import AdminSite, ModelAdmin
    from django.db.models import Model
    from django.http import HttpRequest


def find_object(
    request: HttpRequest, site: AdminSite, app_label: str, model_name: str, object_id: str
) -> tuple[ModelAdmin[Any], Model]:
    """Return the admin and the object, or raise ``Http404`` / ``PermissionDenied``.

    ``object_id`` is quoted as in admin URLs. The object comes from the admin's
    ``get_object`` (so from ``get_queryset(request)``): rows the admin hides stay
    hidden, and an unknown object or model is a 404 like a missing one.
    """
    try:
        model = apps.get_model(app_label, model_name)
    except LookupError as error:
        raise Http404 from error
    model_admin = compat.get_registry(site).get(model)
    if model_admin is None:
        raise Http404
    if not (
        model_admin.has_module_permission(request) and model_admin.has_view_permission(request)
    ):
        raise PermissionDenied
    obj = model_admin.get_object(request, unquote(object_id))
    if obj is None:
        raise Http404
    if not model_admin.has_view_permission(request, obj):
        raise PermissionDenied
    return model_admin, obj
