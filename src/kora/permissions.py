"""Which models a request may see: the single source of truth for Kora's pages.

The dashboard, the global search and every JSON endpoint go through
:func:`visible_model_admins`. A model is visible when its admin grants both
``has_module_permission`` and ``has_view_permission`` (view *or* change) to the user.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from kora import compat

if TYPE_CHECKING:
    from django.contrib.admin import AdminSite, ModelAdmin
    from django.db.models import Model
    from django.http import HttpRequest

logger = logging.getLogger("kora")


def _can_view(request: HttpRequest, model_admin: ModelAdmin[Any]) -> bool:
    try:
        return bool(
            model_admin.has_module_permission(request) and model_admin.has_view_permission(request)
        )
    except Exception:
        # A broken permission method must never grant access, nor break the page.
        logger.exception("Kora could not check permissions of %s.", model_admin)
        return False


def visible_model_admins(
    request: HttpRequest, site: AdminSite
) -> dict[type[Model], ModelAdmin[Any]]:
    """Admins of ``site`` whose model ``request.user`` may view, by app then model."""
    registry = compat.get_registry(site)
    ordered = sorted(registry.items(), key=lambda item: item[0]._meta.label_lower)
    return {model: admin for model, admin in ordered if _can_view(request, admin)}
