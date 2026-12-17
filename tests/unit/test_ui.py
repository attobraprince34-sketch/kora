from typing import cast

import pytest
from django.contrib import admin
from django.test import override_settings

from kora import ui
from kora.conf import DEFAULT_ACCENT, KoraSettings
from kora.dashboard import DashboardView


@pytest.mark.parametrize(
    ("color", "expected"),
    [("#000000", 0.0), ("#ffffff", 1.0), ("#fff", 1.0), ("#808080", 0.2158605)],
)
def test_relative_luminance(color: str, expected: float) -> None:
    assert ui.relative_luminance(color) == pytest.approx(expected, abs=1e-6)


def test_contrast_ratio_bounds_and_symmetry() -> None:
    assert ui.contrast_ratio("#000", "#fff") == pytest.approx(21.0)
    assert ui.contrast_ratio("#fff", "#fff") == pytest.approx(1.0)
    assert ui.contrast_ratio("#4f46e5", "#fff") == ui.contrast_ratio("#fff", "#4f46e5")


@pytest.mark.parametrize(
    ("accent", "expected"),
    [
        (DEFAULT_ACCENT, ui.LIGHT_FOREGROUND),
        ("#10b981", ui.DARK_FOREGROUND),
        ("#facc15", ui.DARK_FOREGROUND),
        ("#111827", ui.LIGHT_FOREGROUND),
    ],
)
def test_accent_foreground(accent: str, expected: str) -> None:
    assert ui.accent_foreground(accent) == expected


def test_default_accent_meets_wcag_aa_for_button_text() -> None:
    assert ui.contrast_ratio(DEFAULT_ACCENT, ui.accent_foreground(DEFAULT_ACCENT)) >= 4.5


def test_context_defaults_to_the_site_header() -> None:
    site = admin.AdminSite()
    site.site_header = "Back office"
    context = ui.build_ui_context(site, KoraSettings())
    assert context["brand"] == "Back office"
    assert context["logo_url"] is None
    assert (context["accent"], context["accent_fg"]) == (DEFAULT_ACCENT, "#ffffff")


@override_settings(STATIC_URL="/assets/")
def test_context_uses_settings() -> None:
    settings = KoraSettings(brand="Shop", logo="img/logo.svg", accent="#facc15")
    context = ui.build_ui_context(admin.site, settings)
    assert (context["brand"], context["logo_url"]) == ("Shop", "/assets/img/logo.svg")
    assert context["accent_fg"] == ui.DARK_FOREGROUND


def test_missing_logo_in_manifest_is_ignored(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def missing(path: str) -> str:
        raise ValueError(path)

    monkeypatch.setattr(ui, "static", missing)
    context = ui.build_ui_context(admin.site, KoraSettings(logo="img/missing.svg"))
    assert context["logo_url"] is None
    assert "img/missing.svg" in caplog.text


def test_lazy_dashboard_is_computed_once(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[object] = []
    dashboard = cast("DashboardView", object())

    def fake(*args: object) -> DashboardView:
        calls.append(args)
        return dashboard

    monkeypatch.setattr(ui, "dashboard_view", fake)
    lazy = ui.LazyDashboard(object(), admin.site, KoraSettings())  # type: ignore[arg-type]
    assert lazy() is dashboard
    assert lazy() is dashboard
    assert len(calls) == 1


def test_lazy_dashboard_failure_gives_none(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def explode(*args: object) -> None:
        raise RuntimeError("boom")

    monkeypatch.setattr(ui, "dashboard_view", explode)
    assert ui.LazyDashboard(object(), admin.site, KoraSettings())() is None  # type: ignore[arg-type]
    assert "could not build the dashboard" in caplog.text


def test_dashboard_only_with_a_request_and_when_enabled() -> None:
    assert "dashboard" not in ui.build_ui_context(admin.site, KoraSettings())
    request = object()
    assert "dashboard" in ui.build_ui_context(admin.site, KoraSettings(), request)  # type: ignore[arg-type]
    disabled = KoraSettings(dashboard=False)
    assert "dashboard" not in ui.build_ui_context(admin.site, disabled, request)  # type: ignore[arg-type]
