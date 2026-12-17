"""Template context for Kora's theme, added to the admin site's ``each_context``."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any, Final

from django.templatetags.static import static
from django.urls import reverse
from django.utils.translation import gettext

from kora import __version__
from kora.dashboard import dashboard_view

if TYPE_CHECKING:
    from django.contrib.admin import AdminSite
    from django.http import HttpRequest

    from kora.conf import KoraSettings
    from kora.dashboard import DashboardView

logger = logging.getLogger("kora")

LIGHT_FOREGROUND: Final = "#ffffff"
DARK_FOREGROUND: Final = "#111827"


def _channel(value: int) -> float:
    srgb = value / 255
    return srgb / 12.92 if srgb <= 0.04045 else ((srgb + 0.055) / 1.055) ** 2.4


def relative_luminance(hex_color: str) -> float:
    """WCAG relative luminance of ``#rgb`` / ``#rrggbb`` (already validated by ``conf``)."""
    digits = hex_color.lstrip("#")
    if len(digits) == 3:
        digits = "".join(c * 2 for c in digits)
    red, green, blue = (int(digits[i : i + 2], 16) for i in (0, 2, 4))
    return 0.2126 * _channel(red) + 0.7152 * _channel(green) + 0.0722 * _channel(blue)


def contrast_ratio(first: str, second: str) -> float:
    """WCAG contrast ratio between two colours (1 to 21)."""
    lighter, darker = sorted((relative_luminance(first), relative_luminance(second)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


def accent_foreground(accent: str) -> str:
    """Text colour (white or near-black) with the best contrast on ``accent``."""
    on_light = contrast_ratio(accent, LIGHT_FOREGROUND)
    on_dark = contrast_ratio(accent, DARK_FOREGROUND)
    return LIGHT_FOREGROUND if on_light >= on_dark else DARK_FOREGROUND


def _logo_url(path: str | None) -> str | None:
    if not path:
        return None
    try:
        return static(path)
    except ValueError:
        logger.warning("Kora logo %r is missing from the static files manifest.", path)
        return None


class LazyDashboard:
    """The index dashboard, computed on first use by a template, then remembered.

    Templates call it when they resolve ``kora.dashboard`` (Django calls callables),
    so pages that never mention it pay nothing. A failure is logged and yields
    ``None``: the index then renders Django's own content.
    """

    def __init__(self, request: HttpRequest, site: AdminSite, settings: KoraSettings) -> None:
        self._arguments = (request, site, settings)
        self._computed = False
        self._value: DashboardView | None = None

    def __call__(self) -> DashboardView | None:
        """Return the dashboard, computing it on the first call."""
        if not self._computed:
            self._computed = True
            try:
                self._value = dashboard_view(*self._arguments)
            except Exception:
                logger.exception("Kora could not build the dashboard; stock index page.")
        return self._value


def _palette_items(site: AdminSite, available_apps: list[dict[str, Any]]) -> list[dict[str, str]]:
    """Navigation entries: home, then each model's list and add page the user may open."""
    items = [{"label": gettext("Home"), "group": "", "url": reverse(f"{site.name}:index")}]
    for app in available_apps:
        for model in app.get("models", ()):
            name = str(model.get("name", ""))
            if model.get("admin_url"):
                items.append({"label": name, "group": str(app["name"]), "url": model["admin_url"]})
            if model.get("add_url"):
                verbose = model["model"]._meta.verbose_name if "model" in model else name
                items.append(
                    {
                        "label": gettext("Add %(model)s") % {"model": verbose},
                        "group": str(app["name"]),
                        "url": model["add_url"],
                    }
                )
    return items


def palette_context(site: AdminSite, available_apps: list[dict[str, Any]]) -> dict[str, object]:
    """Build the command palette data, passed to ``palette.js`` with ``json_script``."""
    return {
        "searchUrl": reverse(f"{site.name}:kora_search"),
        "items": _palette_items(site, available_apps),
        "strings": {
            "pages": gettext("Pages"),
            "objects": gettext("Objects"),
            "searching": gettext("Searching…"),
            "noResults": gettext("No results."),
            "truncated": gettext("Only the first results are shown: refine your search."),
            "error": gettext("The search failed."),
            "count": gettext("%(count)s results"),
        },
    }


def build_ui_context(
    site: AdminSite,
    settings: KoraSettings,
    request: HttpRequest | None = None,
    available_apps: list[dict[str, Any]] | None = None,
) -> dict[str, object]:
    """Values used by Kora's templates; their presence marks a page as Kora-enabled."""
    context: dict[str, object] = {
        "brand": settings.brand or str(site.site_header),
        "logo_url": _logo_url(settings.logo),
        "accent": settings.accent,
        "accent_fg": accent_foreground(settings.accent),
        "version": __version__,
    }
    if request is not None and settings.dashboard:
        context["dashboard"] = LazyDashboard(request, site, settings)
    if settings.command_palette and available_apps:
        context["palette"] = palette_context(site, available_apps)
    return context
