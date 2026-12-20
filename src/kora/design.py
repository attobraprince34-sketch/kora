"""Kora's colour tokens, computed from the accent colour (ADR 0011).

Kora has one design: an icon rail, light cards with rounded corners, and charts in
the accent, green and red. The only colour a project chooses is ``KORA["accent"]``;
everything else derives from it here, in Python, so that every token is checked
for WCAG contrast (see ``tests/unit/test_design.py``) before reaching the page.
"""

from __future__ import annotations

import colorsys
from typing import TYPE_CHECKING, Final

from kora.colors import BLACK, WHITE, best_foreground, contrast_ratio, mix, readable_on, rgb
from kora.conf import DEFAULT_ACCENT

if TYPE_CHECKING:
    from collections.abc import Mapping

DEFAULT_ACCENT_DARK: Final = "#5b7cfa"
"""Brighter night blue, the default accent of the dark theme."""

THEMES: Final = ("light", "dark")
NEUTRAL_NAMES: Final = (
    "bg",
    "surface",
    "surface-2",
    "border",
    "border-strong",
    "input-border",
    "text",
    "muted",
)
NEUTRALS: Final[Mapping[str, tuple[str, ...]]] = {
    "light": (
        "#f6f6f8",
        "#ffffff",
        "#f2f2f5",
        "#e3e3e8",
        "#c9c9d1",
        "#8b8b96",
        "#18181b",
        "#55555f",
    ),
    "dark": (
        "#0c0c10",
        "#15151c",
        "#1c1c25",
        "#2a2a35",
        "#3d3d4a",
        "#6c6c7c",
        "#ededf0",
        "#a5a5b2",
    ),
}
MIN_FILL_CONTRAST: Final = 3.0
"""WCAG 1.4.11: buttons, bars and marks against the page."""
SOFT_WEIGHT: Final = 0.14
"""Share of the accent in ``--kora-accent-soft`` (icon chips, active item)."""
MIN_SERIES_ROOM: Final = 1.5
"""Below this contrast between the accent and black / white, series move to the surface."""


def _shift_lightness(color: str, amount: float) -> str:
    red, green, blue = (channel / 255 for channel in rgb(color))
    hue, lightness, saturation = colorsys.rgb_to_hls(red, green, blue)
    shifted = colorsys.hls_to_rgb(hue, min(max(lightness + amount, 0.0), 1.0), saturation)
    return "#" + "".join(f"{round(channel * 255):02x}" for channel in shifted)


def theme_accent(accent: str, theme: str) -> str:
    """Return the accent used as a fill in ``theme``, visible (3:1) on the page background."""
    if theme == "dark" and accent == DEFAULT_ACCENT:
        return DEFAULT_ACCENT_DARK
    background = NEUTRALS[theme][0]
    toward = WHITE if theme == "dark" else BLACK
    candidates = (mix(accent, toward, step / 20) for step in range(21))
    visible = (c for c in candidates if contrast_ratio(c, background) >= MIN_FILL_CONTRAST)
    return next(visible, toward)


SERIES_GREEN: Final[Mapping[str, str]] = {"light": "#16a34a", "dark": "#4ade80"}
SERIES_RED: Final[Mapping[str, str]] = {"light": "#b91c1c", "dark": "#ef4444"}
"""Green and red series; their lightness differs so deuteranopes still tell them apart."""
HUE_CLASH: Final = 40 / 360
"""An accent this close in hue to the green or the red takes an accent shade instead."""
MIN_CLASH_SATURATION: Final = 0.25
"""Below this saturation an accent is grey enough to sit next to any hue."""


def _clashes(color: str, other: str) -> bool:
    """Whether ``color`` would read as the same hue as ``other`` in a chart."""
    first = colorsys.rgb_to_hls(*(channel / 255 for channel in rgb(color)))
    second = colorsys.rgb_to_hls(*(channel / 255 for channel in rgb(other)))
    if first[2] < MIN_CLASH_SATURATION:
        return False
    gap = abs(first[0] - second[0])
    return min(gap, 1 - gap) < HUE_CLASH


def _series(fill: str, surface: str, toward: str, theme: str) -> dict[str, str]:
    """Chart series: the accent, green, a light shade, red, a deep shade.

    Green and red are never neighbours (in a stack or around a donut), and
    legends and labels carry each series' identity. A mid-tone accent fans its
    shades out both ways (towards the surface and towards black or white); an
    accent already near that extreme (graphite, near-white) only has room towards
    the surface, so its shades are spread over that range instead.
    """
    if contrast_ratio(fill, toward) >= MIN_SERIES_ROOM:
        light, deep = mix(fill, surface, 0.5), mix(fill, toward, 0.45)
        spare_light, spare_deep = mix(fill, surface, 0.8), mix(fill, toward, 0.72)
    else:
        light, deep = mix(fill, surface, 0.62), mix(fill, surface, 0.32)
        spare_light, spare_deep = mix(fill, surface, 0.8), mix(fill, surface, 0.47)
    green, red = SERIES_GREEN[theme], SERIES_RED[theme]
    return {
        "chart-1": fill,
        "chart-2": spare_light if _clashes(fill, green) else green,
        "chart-3": light,
        "chart-4": spare_deep if _clashes(fill, red) else red,
        "chart-5": deep,
    }


def theme_tokens(theme: str, accent: str = DEFAULT_ACCENT) -> dict[str, str]:
    """Every colour of ``theme`` ("light" / "dark"), as ``--kora-<name>`` without the prefix."""
    values = dict(zip(NEUTRAL_NAMES, NEUTRALS[theme], strict=True))
    fill = theme_accent(accent, theme)
    toward = WHITE if theme == "dark" else BLACK
    surface = values["surface"]
    soft = mix(surface, fill, SOFT_WEIGHT)
    grounds = (values["bg"], surface, values["surface-2"])
    accent_text = readable_on(fill, (*grounds, soft), toward)
    accent_2 = _shift_lightness(fill, 0.16 if theme == "light" else 0.1)
    return {
        **values,
        "accent": fill,
        "accent-2": accent_2,
        "accent-soft": soft,
        "accent-fg": best_foreground(fill),
        "accent-text": accent_text,
        "sidebar-bg": surface,
        "sidebar-text": values["text"],
        "sidebar-muted": values["muted"],
        "sidebar-hover": values["surface-2"],
        "nav-active-bg": soft,
        "nav-active-text": accent_text,
        **_series(fill, surface, toward, theme),
    }


def design_payload(accent: str = DEFAULT_ACCENT) -> dict[str, dict[str, str]]:
    """Light and dark tokens, for ``kora-theme.js`` (through a meta tag, CSP-safe)."""
    return {theme: theme_tokens(theme, accent) for theme in THEMES}
