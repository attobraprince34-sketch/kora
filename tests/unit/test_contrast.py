"""WCAG 2.2 AA contrast of the CSS theme tokens (tokens.css), in both themes."""

import itertools
import re
from pathlib import Path

import pytest

from kora import design
from kora.colors import MIN_TEXT_CONTRAST, contrast_ratio

TOKENS = Path(__file__).parents[2] / "frontend" / "src" / "css" / "tokens.css"
TEXT = ["text", "muted", "success", "danger", "warning"]
BACKGROUNDS = ["bg", "surface", "surface-2"]
UI_COMPONENT_CONTRAST = 3.0  # WCAG 1.4.11: boundaries of form fields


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
def test_python_neutrals_match_the_tokens(theme: str) -> None:
    tokens = THEMES[theme]
    assert design.NEUTRALS[theme] == tuple(tokens[name] for name in design.NEUTRAL_NAMES)


@pytest.mark.parametrize(
    ("theme", "text", "background"),
    [(t, fg, bg) for t in THEMES for fg in TEXT for bg in BACKGROUNDS],
)
def test_text_tokens_meet_aa(theme: str, text: str, background: str) -> None:
    tokens = THEMES[theme]
    assert contrast_ratio(tokens[text], tokens[background]) >= MIN_TEXT_CONTRAST


@pytest.mark.parametrize(("theme", "background"), list(itertools.product(THEMES, BACKGROUNDS)))
def test_form_field_borders_are_perceivable(theme: str, background: str) -> None:
    tokens = THEMES[theme]
    ratio = contrast_ratio(tokens["input-border"], tokens[background])
    assert ratio >= UI_COMPONENT_CONTRAST
