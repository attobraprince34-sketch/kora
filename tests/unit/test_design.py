"""Colour tokens derived from the accent (kora.design): WCAG contrast for any accent."""

import itertools

import pytest

from kora import design
from kora.colors import MIN_TEXT_CONTRAST, contrast_ratio
from kora.conf import DEFAULT_ACCENT

STEPS = (0x00, 0x33, 0x66, 0x99, 0xCC, 0xFF)
ACCENTS = [f"#{r:02x}{g:02x}{b:02x}" for r, g, b in itertools.product(STEPS, repeat=3)]
CASES = list(itertools.product(ACCENTS, design.THEMES))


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


@pytest.mark.parametrize("theme", design.THEMES)
def test_default_series_are_told_apart(theme: str) -> None:
    tokens = design.theme_tokens(theme)
    series = [tokens[f"chart-{index}"] for index in range(1, 6)]
    assert min(contrast_ratio(a, b) for a, b in itertools.combinations(series, 2)) >= 1.4


def test_series_are_distinct_shades() -> None:
    tokens = design.theme_tokens("light")
    series = [tokens[f"chart-{index}"] for index in range(1, 6)]
    assert len(set(series)) == len(series)


def test_payload_has_both_themes_and_only_hex_values() -> None:
    payload = design.design_payload("#facc15")
    assert set(payload) == {"light", "dark"}
    for tokens in payload.values():
        assert all(value.startswith("#") and len(value) == 7 for value in tokens.values())
