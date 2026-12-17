import pytest
from django.contrib import admin
from django.core import checks
from django.test import modify_settings, override_settings

from kora import compat
from kora.checks import (
    check_installed_apps,
    check_model_admins,
    check_settings,
    installed_apps_messages,
    model_admin_messages,
)
from tests.testapp.models import Order


def _ids(messages: list[checks.CheckMessage]) -> list[str | None]:
    return [message.id for message in messages]


def test_kora_before_admin_is_valid() -> None:
    assert installed_apps_messages(["kora", "django.contrib.admin", "django.contrib.auth"]) == []


def test_kora_after_admin_is_a_warning() -> None:
    messages = installed_apps_messages(["django.contrib.admin", "kora"])
    assert _ids(messages) == ["kora.W001"]
    assert isinstance(messages[0], checks.Warning)


def test_missing_admin_is_a_warning() -> None:
    assert _ids(installed_apps_messages(["kora", "django.contrib.auth"])) == ["kora.W002"]


def test_installed_apps_check_uses_the_app_registry() -> None:
    assert check_installed_apps() == []


def test_settings_check_is_silent_by_default() -> None:
    assert check_settings() == []


@override_settings(KORA={"accent": "red", "unknown": 1})
def test_settings_check_reports_errors_and_warnings() -> None:
    messages = check_settings()
    assert sorted(_ids(messages), key=str) == ["kora.E001", "kora.W003"]
    assert all(message.obj == "settings.KORA" for message in messages)


@override_settings(KORA=["not", "a", "dict"])
def test_settings_check_reports_non_dict() -> None:
    assert _ids(check_settings()) == ["kora.E001"]


def test_model_admin_check_is_silent_for_the_test_project() -> None:
    assert check_model_admins() == []


def _site_with(admin_class: type[admin.ModelAdmin]) -> admin.AdminSite:
    site = admin.AdminSite(name="checks_test")
    site.register(Order, admin_class)
    return site


@pytest.mark.parametrize("value", ["placed_at", "updated_at", None])
def test_valid_kora_date_field(value: str | None) -> None:
    attrs = {} if value is None else {"kora_date_field": value}
    site = _site_with(type("OrderAdmin", (admin.ModelAdmin,), attrs))
    assert model_admin_messages(compat.get_registry(site)) == []


@pytest.mark.parametrize("value", ["missing", "total", 3])
def test_invalid_kora_date_field(value: object) -> None:
    site = _site_with(type("OrderAdmin", (admin.ModelAdmin,), {"kora_date_field": value}))
    messages = model_admin_messages(compat.get_registry(site))
    assert _ids(messages) == ["kora.E002"]
    assert "testapp.Order" in messages[0].msg


def test_model_admin_check_without_admin_app() -> None:
    with modify_settings(INSTALLED_APPS={"remove": ["django.contrib.admin"]}):
        assert check_model_admins() == []


@override_settings(KORA={"disabled_features": ["select_related", "nope"]})
def test_unknown_globally_disabled_feature() -> None:
    messages = check_settings()
    assert _ids(messages) == ["kora.W004"]
    assert "nope" in messages[0].msg


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (["select_related"], []),
        ((), []),
        (["unknown"], ["kora.W005"]),
        ("select_related", ["kora.W005"]),
        ([3], ["kora.W005"]),
    ],
)
def test_admin_disabled_features_check(value: object, expected: list[str]) -> None:
    site = _site_with(type("OrderAdmin", (admin.ModelAdmin,), {"kora_disabled_features": value}))
    assert _ids(model_admin_messages(compat.get_registry(site))) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (["total"], []),
        ((), []),
        (["status"], ["kora.E003"]),
        (["missing"], ["kora.E003"]),
        ("total", ["kora.E003"]),
    ],
)
def test_kpi_sum_check(value: object, expected: list[str]) -> None:
    site = _site_with(type("OrderAdmin", (admin.ModelAdmin,), {"kora_kpi_sum": value}))
    messages = model_admin_messages(compat.get_registry(site))
    assert _ids(messages) == expected
    if expected:
        assert "total" in (messages[0].hint or "")


@pytest.mark.parametrize(
    ("value", "expected"), [(True, []), (False, []), (None, []), ("yes", ["kora.E004"])]
)
def test_dashboard_attribute_check(value: object, expected: list[str]) -> None:
    site = _site_with(type("OrderAdmin", (admin.ModelAdmin,), {"kora_dashboard": value}))
    assert _ids(model_admin_messages(compat.get_registry(site))) == expected
