"""Colour tokens derived from the accent (kora.design): WCAG contrast for any accent."""

import itertools
import math

import pytest

from kora import design
from kora.colors import MIN_TEXT_CONTRAST, contrast_ratio, rgb
from kora.conf import DEFAULT_ACCENT

STEPS = (0x00, 0x33, 0x66, 0x99, 0xCC, 0xFF)
ACCENTS = [f"#{r:02x}{g:02x}{b:02x}" for r, g, b in itertools.product(STEPS, repeat=3)]
CASES = list(itertools.product(ACCENTS, design.THEMES))
MIN_SERIES_DISTANCE = 8.0
"""OKLab distance (x100) between two series, with normal vision and simulated CVD."""
CVD = {
    "normal": ((1, 0, 0), (0, 1, 0), (0, 0, 1)),
    "protan": (
        (0.152286, 1.052583, -0.204868),
        (0.114503, 0.786281, 0.099216),
        (-0.003882, -0.048116, 1.051998),
    ),
    "deutan": (
        (0.367322, 0.860646, -0.227968),
        (0.280085, 0.672501, 0.047413),
        (-0.01182, 0.04294, 0.968881),
    ),
    "tritan": (
        (1.255528, -0.076749, -0.178779),
        (-0.078411, 0.930809, 0.147602),
        (0.004733, 0.691367, 0.3039),
    ),
}
"""Machado et al. (2009) simulation matrices, severity 1, on linear RGB."""


def _oklab(color: str, vision: str) -> tuple[float, float, float]:
    linear = [
        c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
        for c in (v / 255 for v in rgb(color))
    ]
    r, g, b = (
        min(max(sum(w * c for w, c in zip(row, linear, strict=True)), 0.0), 1.0)
        for row in CVD[vision]
    )
    lms = (
        (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b) ** (1 / 3),
        (0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b) ** (1 / 3),
        (0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b) ** (1 / 3),
    )
    return (
        0.2104542553 * lms[0] + 0.7936177850 * lms[1] - 0.0040720468 * lms[2],
        1.9779984951 * lms[0] - 2.4285922050 * lms[1] + 0.4505937099 * lms[2],
        0.0259040371 * lms[0] + 0.7827717662 * lms[1] - 0.8086757660 * lms[2],
    )


def _distance(first: str, second: str, vision: str) -> float:
    return 100 * math.dist(_oklab(first, vision), _oklab(second, vision))


@pytest.mark.parametrize(("accent", "theme"), CASES)
def test_accent_tokens_are_readable(accent: str, theme: str) -> None:
    tokens = design.theme_tokens(theme, accent)
    grounds = (tokens["bg"], tokens["surface"], tokens["surface-2"], tokens["accent-soft"])
    # Text on the accent (buttons) and the accent as text (links).
    assert contrast_ratio(tokens["accent"], tokens["accent-fg"]) >= MIN_TEXT_CONTRAST
    for ground in grounds:
        assert contrast_ratio(tokens["accent-text"], ground) >= MIN_TEXT_CONTRAST, (ground, tokens)
    # The active navigation item and the accent as a fill (bars, focus) on the page.
    assert contrast_ratio(tokens["nav-active-text"], tokens["nav-active-bg"]) >= MIN_TEXT_CONTRAST
    assert contrast_ratio(tokens["accent"], tokens["bg"]) >= design.MIN_FILL_CONTRAST


@pytest.mark.parametrize("theme", design.THEMES)
def test_neutral_text_is_readable(theme: str) -> None:
    tokens = design.theme_tokens(theme)
    for name in ("text", "muted", "sidebar-text", "sidebar-muted"):
        for ground in ("bg", "surface", "surface-2"):
            assert contrast_ratio(tokens[name], tokens[ground]) >= MIN_TEXT_CONTRAST


def test_default_accent_per_theme() -> None:
    assert design.theme_tokens("light")["accent"] == DEFAULT_ACCENT
    assert design.theme_tokens("dark")["accent"] == design.DEFAULT_ACCENT_DARK


def test_a_dark_accent_is_lightened_in_the_dark_theme() -> None:
    accent = design.theme_accent("#000033", "dark")
    assert accent != "#000033"
    assert contrast_ratio(accent, design.NEUTRALS["dark"][0]) >= design.MIN_FILL_CONTRAST


@pytest.mark.parametrize(("theme", "vision"), list(itertools.product(design.THEMES, CVD)))
def test_default_series_are_told_apart(theme: str, vision: str) -> None:
    tokens = design.theme_tokens(theme)
    series = [tokens[f"chart-{index}"] for index in range(1, 6)]
    pairs = itertools.combinations(series, 2)
    assert min(_distance(a, b, vision) for a, b in pairs) >= MIN_SERIES_DISTANCE


@pytest.mark.parametrize("theme", design.THEMES)
def test_default_series_add_green_and_red(theme: str) -> None:
    tokens = design.theme_tokens(theme)
    assert tokens["chart-2"] == design.SERIES_GREEN[theme]
    assert tokens["chart-4"] == design.SERIES_RED[theme]


@pytest.mark.parametrize(
    ("accent", "slot", "colour"), [("#16a34a", "chart-2", "green"), ("#dc2626", "chart-4", "red")]
)
def test_an_accent_of_the_same_hue_takes_a_shade_instead(
    accent: str, slot: str, colour: str
) -> None:
    tokens = design.theme_tokens("light", accent)
    fixed = design.SERIES_GREEN if colour == "green" else design.SERIES_RED
    assert tokens[slot] != fixed["light"]
    assert len({tokens[f"chart-{index}"] for index in range(1, 6)}) == 5


def test_a_grey_accent_keeps_green_and_red() -> None:
    tokens = design.theme_tokens("light", "#18181b")
    assert (tokens["chart-2"], tokens["chart-4"]) == (
        design.SERIES_GREEN["light"],
        design.SERIES_RED["light"],
    )


def test_series_are_distinct_shades() -> None:
    tokens = design.theme_tokens("light")
    series = [tokens[f"chart-{index}"] for index in range(1, 6)]
    assert len(set(series)) == len(series)


def test_payload_has_both_themes_and_only_hex_values() -> None:
    payload = design.design_payload("#facc15")
    assert set(payload) == {"light", "dark"}
    for tokens in payload.values():
        assert all(value.startswith("#") and len(value) == 7 for value in tokens.values())
