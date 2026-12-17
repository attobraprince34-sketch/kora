"""Start-up orchestration: settings, system checks and the admin site hooks (ADR 0002).

Everything here is wrapped in a fail-safe boundary: Kora must never prevent the
project from starting nor the admin from serving pages.
"""

from __future__ import annotations

import logging
import threading
from typing import TYPE_CHECKING

from django.apps import apps
from django.contrib import admin
from django.core import checks

from kora.augment import AugmentationEngine, default_registry
from kora.checks import (
    ADMIN_APP,
    check_installed_apps,
    check_model_admins,
    check_settings,
)
from kora.conf import get_settings
from kora.ui import build_ui_context
from kora.urls import kora_urlpatterns

if TYPE_CHECKING:
    from django.contrib.admin import AdminSite
    from django.http import HttpRequest
    from django.urls import URLPattern, URLResolver

    from kora.augment import AugmentResult

logger = logging.getLogger("kora")

_lock = threading.Lock()
_INSTALLED_FLAG = "_kora_installed"


def ensure_augmented(site: AdminSite) -> tuple[AugmentResult, ...]:
    """Augment the admins registered on ``site``. Idempotent and thread-safe."""
    with _lock:
        results = AugmentationEngine(default_registry(), get_settings()).augment_site(site)
    for result in results:
        logger.debug("Kora: %s %s %s", result.label, result.status, result.features)
    return results


def install(site: AdminSite) -> None:
    """Install Kora's hooks on ``site``.

    ``get_urls`` augments the registered admins and prepends Kora's routes;
    ``each_context`` adds the ``kora`` theme context (templates render stock Django
    without it).

    Only this site *instance* is touched; other admin sites keep stock behaviour.
    """
    if getattr(site, _INSTALLED_FLAG, False):
        return
    original_get_urls = site.get_urls

    def get_urls() -> list[URLResolver | URLPattern]:
        try:
            ensure_augmented(site)
        except Exception:
            logger.exception("Kora could not augment the admin site; it is left as is.")
        try:
            kora_urls: list[URLResolver | URLPattern] = list(kora_urlpatterns(site))
        except Exception:
            logger.exception("Kora could not build its URLs; its endpoints are disabled.")
            kora_urls = []
        return [*kora_urls, *original_get_urls()]

    original_each_context = site.each_context

    def each_context(request: HttpRequest) -> dict[str, object]:
        context: dict[str, object] = original_each_context(request)
        try:
            apps_list = context.get("available_apps")
            context["kora"] = build_ui_context(
                site, get_settings(), request, apps_list if isinstance(apps_list, list) else None
            )
        except Exception:
            logger.exception("Kora could not build its theme context; stock admin rendering.")
        return context

    # Instance attributes, as documented in ADR 0002: Django's classes stay untouched.
    setattr(site, "get_urls", get_urls)  # noqa: B010 - instance attribute, see above
    setattr(site, "each_context", each_context)  # noqa: B010 - same
    setattr(site, _INSTALLED_FLAG, True)


def run() -> None:
    """Register Kora's checks, load its settings and hook the default admin site."""
    try:
        checks.register(check_installed_apps, checks.Tags.compatibility)
        checks.register(check_settings, checks.Tags.compatibility)
        checks.register(check_model_admins, checks.Tags.admin)
        get_settings()
        if apps.is_installed(ADMIN_APP):
            install(admin.site)
    except Exception:
        logger.exception("Kora failed to start; the Django admin is left untouched.")
