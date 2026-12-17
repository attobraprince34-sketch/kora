"""Django system checks for Kora's configuration.

Problems are reported at start-up (``manage.py check``, ``runserver``…) instead of
raising at runtime.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from django.apps import apps
from django.core import checks

from kora.conf import get_setting_issues

if TYPE_CHECKING:
    from collections.abc import Sequence

    from django.apps import AppConfig

KORA_APP = "kora"
ADMIN_APP = "django.contrib.admin"


def installed_apps_messages(app_names: Sequence[str]) -> list[checks.CheckMessage]:
    """Return the messages for an ordered list of installed application names."""
    if ADMIN_APP not in app_names:
        return [
            checks.Warning(
                "Kora has no effect because django.contrib.admin is not installed.",
                hint=f"Add {ADMIN_APP!r} to INSTALLED_APPS, after 'kora'.",
                id="kora.W002",
            )
        ]
    if app_names.index(ADMIN_APP) < app_names.index(KORA_APP):
        return [
            checks.Warning(
                "'kora' is listed after 'django.contrib.admin' in INSTALLED_APPS, "
                "so the Django admin templates take precedence over Kora's.",
                hint="Move 'kora' before 'django.contrib.admin' in INSTALLED_APPS.",
                id="kora.W001",
            )
        ]
    return []


def check_installed_apps(
    app_configs: Sequence[AppConfig] | None = None, **kwargs: object
) -> list[checks.CheckMessage]:
    """Check that Kora is installed before ``django.contrib.admin``."""
    return installed_apps_messages([config.name for config in apps.get_app_configs()])


def check_settings(
    app_configs: Sequence[AppConfig] | None = None, **kwargs: object
) -> list[checks.CheckMessage]:
    """Report unknown keys and invalid values found in ``settings.KORA``."""
    messages: list[checks.CheckMessage] = []
    for issue in get_setting_issues():
        if issue.level == "error":
            messages.append(checks.Error(issue.message, obj="settings.KORA", id="kora.E001"))
        else:
            messages.append(checks.Warning(issue.message, obj="settings.KORA", id="kora.W003"))
    return messages
