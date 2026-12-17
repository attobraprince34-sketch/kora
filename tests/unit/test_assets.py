"""Built front-end assets: present, within budget, and template hygiene."""

import re
from pathlib import Path

import pytest

import kora

PACKAGE = Path(kora.__file__).parent
STATIC = PACKAGE / "static" / "kora"
TEMPLATES = sorted((PACKAGE / "templates").rglob("*.html"))
BUDGET_BYTES = 200_000


def test_built_assets_are_present() -> None:
    for name in ["kora.css", "kora.js", "kora-theme.js"]:
        assert (STATIC / name).stat().st_size > 0
    assert (STATIC / "fonts" / "inter-latin-wght-normal.woff2").exists()
    assert "Open Font License" in (STATIC / "fonts" / "OFL.txt").read_text(encoding="utf-8")
    assert "MIT License" in (STATIC / "licenses" / "uPlot.txt").read_text(encoding="utf-8")


def test_js_and_css_fit_the_budget() -> None:
    total = sum(p.stat().st_size for p in STATIC.rglob("*") if p.suffix in {".js", ".css"})
    assert total < BUDGET_BYTES, f"{total} bytes of JS + CSS, budget {BUDGET_BYTES}"


# URLs that are identifiers, never fetched: Tailwind's licence banner and the SVG
# namespace passed to document.createElementNS.
NOT_FETCHED = r"https?://(?!tailwindcss\.com\b|www\.w3\.org/2000/svg\b)"


def test_assets_load_nothing_from_a_cdn() -> None:
    for path in STATIC.rglob("*"):
        if path.suffix in {".js", ".css"}:
            assert not re.search(NOT_FETCHED, path.read_text(encoding="utf-8"))


def test_no_preflight_and_only_prefixed_utilities() -> None:
    css = (STATIC / "kora.css").read_text(encoding="utf-8")
    assert "@layer base" not in css  # Tailwind Preflight would fight Django's CSS
    utilities = re.search(r"@layer utilities\{(.*?)\}\}?", css)
    if utilities:
        assert not re.search(
            r"(?<![\w\\:-])\.(collapse|hidden|inline|block|table)\{", utilities.group(1)
        )


@pytest.mark.parametrize("template", TEMPLATES, ids=lambda p: p.relative_to(PACKAGE).as_posix())
def test_templates_have_no_inline_code_or_unsafe_output(template: Path) -> None:
    source = template.read_text(encoding="utf-8")
    assert "style=" not in source
    assert "|safe" not in source
    assert "autoescape off" not in source
    for tag in re.findall(r"<script\b[^>]*>", source):
        assert "src=" in tag, tag
    assert not re.search(r"\son[a-z]+=", source), "inline event handler"


def test_topbar_outweighs_djangos_responsive_header_rules() -> None:
    # Django's responsive.css styles "#header" (an id) as a column below 1024px.
    css = (STATIC / "kora.css").read_text(encoding="utf-8")
    assert "#header.kora-topbar" in css
