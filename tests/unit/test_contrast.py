"""WCAG 2.2 AA contrast of the theme tokens, in both themes and for any accent colour."""

import itertools
import re
from pathlib import Path

import pytest

from kora import ui

TOKENS = Path(__file__).parents[2] / "frontend" / "src" / "css" / "tokens.css"
TEXT = ["text", "muted", "success", "danger", "warning"]
BACKGROUNDS = ["bg", "surface", "surface-2"]
UI_COMPONENT_CONTRAST = 3.0  # WCAG 1.4.11: boundaries of form fields
STEPS = (0x00, 0x33, 0x66, 0x99, 0xCC, 0xFF)
ACCENTS = [f"#{r:02x}{g:02x}{b:02x}" for r, g, b in itertools.product(STEPS, repeat=3)]


def _block(selector: str) -> dict[str, str]:
    css = TOKENS.read_text(encoding="utf-8")
    start = css.index(selector)
    body = css[start : css.index("}", start)]
    return dict(re.findall(r"--kora-([\w-]+):\s*(#[0-9a-f]{6});", body))


THEMES = {
    "light": _block(':root,\nhtml[data-theme="light"]'),
    "dark": _block('html[data-theme="dark"]'),
}


def test_system_dark_theme_matches_the_explicit_one() -> None:
    assert _block('html:not([data-theme="light"])') == THEMES["dark"]


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_python_backgrounds_match_the_tokens(theme: str) -> None:
    tokens = THEMES[theme]
    assert ui.THEME_BACKGROUNDS[theme] == tuple(tokens[name] for name in BACKGROUNDS)


@pytest.mark.parametrize(
    ("theme", "text", "background"),
    [(t, fg, bg) for t in THEMES for fg in TEXT for bg in BACKGROUNDS],
)
def test_text_tokens_meet_aa(theme: str, text: str, background: str) -> None:
    tokens = THEMES[theme]
    assert ui.contrast_ratio(tokens[text], tokens[background]) >= ui.MIN_TEXT_CONTRAST


@pytest.mark.parametrize(("theme", "background"), list(itertools.product(THEMES, BACKGROUNDS)))
def test_form_field_borders_are_perceivable(theme: str, background: str) -> None:
    tokens = THEMES[theme]
    ratio = ui.contrast_ratio(tokens["input-border"], tokens[background])
    assert ratio >= UI_COMPONENT_CONTRAST


@pytest.mark.parametrize("accent", ACCENTS)
def test_any_accent_gets_readable_text_and_links(accent: str) -> None:
    assert ui.contrast_ratio(accent, ui.accent_foreground(accent)) >= ui.MIN_TEXT_CONTRAST
    for theme, backgrounds in ui.THEME_BACKGROUNDS.items():
        link = ui.accent_text(accent, theme)
        tinted = ui.mix(backgrounds[1], accent, ui.ACCENT_SOFT_OPACITY)
        for background in (*backgrounds, tinted):
            assert ui.contrast_ratio(link, background) >= ui.MIN_TEXT_CONTRAST, (theme, link)


def test_accent_text_changes_the_accent_only_as_needed() -> None:
    assert ui.accent_text("#1d4ed8", "light") == "#1d4ed8"  # already readable
    assert ui.accent_text("#ffffff", "dark") == "#ffffff"
    darker = ui.accent_text("#facc15", "light")
    assert ui.relative_luminance(darker) < ui.relative_luminance("#facc15")


def test_mix() -> None:
    assert ui.mix("#000000", "#ffffff", 0.5) == "#808080"
    assert ui.mix("#123456", "#ffffff", 0) == "#123456"
    assert ui.mix("#abc", "#000", 1) == "#000000"
