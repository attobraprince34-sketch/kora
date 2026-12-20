"""Kora's routes, prepended to the admin site's own (ADR 0002)."""

from __future__ import annotations

from functools import partial
from typing import TYPE_CHECKING

from django.urls import URLPattern, path
from django.views.i18n import set_language

from kora import views

if TYPE_CHECKING:
    from django.contrib.admin import AdminSite


def kora_urlpatterns(site: AdminSite) -> list[URLPattern]:
    """Return Kora's URL patterns for ``site``; every view goes through ``admin_view``."""
    return [
        path(
            "kora/fk-search/",
            site.admin_view(partial(views.fk_search, site=site)),
            name="kora_fk_search",
        ),
        path(
            "kora/widget/<str:widget_id>/",
            site.admin_view(partial(views.dashboard_widget, site=site)),
            name="kora_widget",
        ),
        path(
            "kora/doctor/",
            site.admin_view(partial(views.doctor, site=site)),
            name="kora_doctor",
        ),
        path(
            "kora/related/",
            site.admin_view(partial(views.related_objects, site=site)),
            name="kora_related",
        ),
        path(
            "kora/peek/",
            site.admin_view(partial(views.quick_peek, site=site)),
            name="kora_peek",
        ),
        path(
            "kora/language/",
            site.admin_view(set_language),
            name="kora_language",
        ),
        path(
            "kora/search/",
            site.admin_view(partial(views.global_search, site=site)),
            name="kora_search",
        ),
    ]
