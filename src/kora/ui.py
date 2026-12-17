"""Template context for Kora's theme, added to the admin site's ``each_context``."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Final

from django.templatetags.static import static

from kora import __version__

if TYPE_CHECKING:
    from django.contrib.admin import AdminSite

    from kora.conf import KoraSettings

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


def build_ui_context(site: AdminSite, settings: KoraSettings) -> dict[str, object]:
    """Values used by Kora's templates; their presence marks a page as Kora-enabled."""
    return {
        "brand": settings.brand or str(site.site_header),
        "logo_url": _logo_url(settings.logo),
        "accent": settings.accent,
        "accent_fg": accent_foreground(settings.accent),
        "version": __version__,
    }
