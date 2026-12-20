"""Colour arithmetic on ``#rrggbb`` strings: blending and WCAG contrast."""

from __future__ import annotations

from typing import Final

WHITE: Final = "#ffffff"
BLACK: Final = "#000000"
MIN_TEXT_CONTRAST: Final = 4.5  # WCAG 2.2 AA, normal text
MIX_STEPS: Final = 20


def _channel(value: int) -> float:
    srgb = value / 255
    return srgb / 12.92 if srgb <= 0.04045 else ((srgb + 0.055) / 1.055) ** 2.4


def rgb(hex_color: str) -> tuple[int, int, int]:
    """``#rgb`` / ``#rrggbb`` as integer channels."""
    digits = hex_color.lstrip("#")
    if len(digits) == 3:
        digits = "".join(c * 2 for c in digits)
    red, green, blue = (int(digits[i : i + 2], 16) for i in (0, 2, 4))
    return red, green, blue


def mix(color: str, other: str, weight: float) -> str:
    """Blend ``weight`` of ``other`` into ``color`` (sRGB), as ``#rrggbb``."""
    channels = (round(a + (b - a) * weight) for a, b in zip(rgb(color), rgb(other), strict=True))
    return "#" + "".join(f"{value:02x}" for value in channels)


def relative_luminance(hex_color: str) -> float:
    """WCAG relative luminance."""
    red, green, blue = rgb(hex_color)
    return 0.2126 * _channel(red) + 0.7152 * _channel(green) + 0.0722 * _channel(blue)


def contrast_ratio(first: str, second: str) -> float:
    """WCAG contrast ratio between two colours (1 to 21)."""
    lighter, darker = sorted((relative_luminance(first), relative_luminance(second)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


def best_foreground(background: str) -> str:
    """White or black, whichever contrasts most with ``background``."""
    on_white = contrast_ratio(background, WHITE)
    on_black = contrast_ratio(background, BLACK)
    return WHITE if on_white >= on_black else BLACK


def readable_on(color: str, backgrounds: tuple[str, ...], toward: str) -> str:
    """``color`` moved toward ``toward`` just enough to reach AA on every background."""
    for step in range(MIX_STEPS + 1):
        candidate = mix(color, toward, step / MIX_STEPS)
        if all(contrast_ratio(candidate, bg) >= MIN_TEXT_CONTRAST for bg in backgrounds):
            return candidate
    return toward
