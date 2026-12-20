"""Colour arithmetic and WCAG contrast (kora.colors)."""

import pytest

from kora import colors


@pytest.mark.parametrize(
    ("color", "expected"),
    [("#000000", 0.0), ("#ffffff", 1.0), ("#fff", 1.0), ("#808080", 0.2158605)],
)
def test_relative_luminance(color: str, expected: float) -> None:
    assert colors.relative_luminance(color) == pytest.approx(expected, abs=1e-6)


def test_contrast_ratio_bounds_and_symmetry() -> None:
    assert colors.contrast_ratio("#000", "#fff") == pytest.approx(21.0)
    assert colors.contrast_ratio("#fff", "#fff") == pytest.approx(1.0)
    assert colors.contrast_ratio("#4f46e5", "#fff") == colors.contrast_ratio("#fff", "#4f46e5")


def test_mix() -> None:
    assert colors.mix("#000000", "#ffffff", 0.5) == "#808080"
    assert colors.mix("#123456", "#ffffff", 0) == "#123456"
    assert colors.mix("#abc", "#000", 1) == "#000000"


@pytest.mark.parametrize(
    ("background", "expected"),
    [("#111827", colors.WHITE), ("#facc15", colors.BLACK), ("#059669", colors.BLACK)],
)
def test_best_foreground(background: str, expected: str) -> None:
    assert colors.best_foreground(background) == expected


def test_readable_on_moves_the_colour_only_as_needed() -> None:
    assert colors.readable_on("#1d4ed8", ("#ffffff",), colors.BLACK) == "#1d4ed8"
    darker = colors.readable_on("#facc15", ("#ffffff",), colors.BLACK)
    assert colors.relative_luminance(darker) < colors.relative_luminance("#facc15")
    assert colors.contrast_ratio(darker, "#ffffff") >= colors.MIN_TEXT_CONTRAST


def test_readable_on_falls_back_to_the_extreme() -> None:
    # No blend of white toward white reaches 4.5:1 on white.
    assert colors.readable_on("#ffffff", ("#ffffff",), colors.WHITE) == colors.WHITE
