from django.core import checks
from django.test import override_settings

from kora.checks import check_installed_apps, check_settings, installed_apps_messages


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
