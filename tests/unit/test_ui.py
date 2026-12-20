import json
from typing import Any, cast

import pytest
from django.contrib import admin
from django.test import override_settings

from kora import ui
from kora.conf import DEFAULT_ACCENT, KoraSettings
from kora.dashboard import DashboardView
from tests.testapp.models import Order


def test_context_defaults_to_the_site_header() -> None:
    site = admin.AdminSite()
    site.site_header = "Back office"
    context = ui.build_ui_context(site, KoraSettings())
    assert context["brand"] == "Back office"
    assert context["logo_url"] is None
    assert (context["accent"], context["accent_fg"]) == (DEFAULT_ACCENT, "#ffffff")
    tokens = json.loads(str(context["design_tokens"]))
    assert tokens["light"]["accent"] == DEFAULT_ACCENT
    assert context["icons"] == "/static/kora/icons.svg"


@override_settings(STATIC_URL="/assets/")
def test_context_uses_settings() -> None:
    settings = KoraSettings(brand="Shop", logo="img/logo.svg", accent="#facc15")
    context = ui.build_ui_context(admin.site, settings)
    assert (context["brand"], context["logo_url"]) == ("Shop", "/assets/img/logo.svg")
    assert context["accent_fg"] == "#000000"
    assert json.loads(str(context["design_tokens"]))["dark"]["accent"] == "#facc15"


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


def test_model_icons_are_added_to_the_app_list() -> None:
    apps: list[dict[str, Any]] = [
        {"app_label": "testapp", "models": [{"model": Order}, {"name": "No model"}]}
    ]
    ui.build_ui_context(admin.site, KoraSettings(), available_apps=apps)
    assert apps[0]["kora_icon"] == "folder"
    assert apps[0]["models"][0]["kora_icon"] == "shopping-cart"
    assert "kora_icon" not in apps[0]["models"][1]


def test_icon_failure_never_breaks_the_page(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def explode(*args: object) -> None:
        raise RuntimeError("boom")

    monkeypatch.setattr(ui, "annotate_icons", explode)
    apps = [{"app_label": "testapp", "models": [{"model": Order}]}]
    context = ui.build_ui_context(admin.site, KoraSettings(), available_apps=apps)
    assert context["brand"]
    assert "could not choose the model icons" in caplog.text
