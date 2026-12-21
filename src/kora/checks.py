"""Django system checks for Kora's configuration.

Problems are reported at start-up (``manage.py check``, ``runserver``…) instead of
raising at runtime.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from django.apps import apps
from django.contrib import admin
from django.core import checks

from kora import compat
from kora.augment.registry import default_registry
from kora.conf import get_setting_issues, get_settings
from kora.images import ADMIN_FIELD
from kora.introspection.heuristics import date_override, image_fields, numeric_fields

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from django.apps import AppConfig
    from django.contrib.admin import ModelAdmin
    from django.db.models import Model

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
    unknown = sorted(get_settings().disabled_features - set(default_registry().keys))
    if unknown:
        messages.append(
            checks.Warning(
                f"KORA['disabled_features'] contains unknown features {unknown}.",
                hint=f"Known features: {', '.join(default_registry().keys)}.",
                obj="settings.KORA",
                id="kora.W004",
            )
        )
    return messages


def model_admin_messages(
    registry: Mapping[type[Model], ModelAdmin[Any]],
) -> list[checks.CheckMessage]:
    """Validate the optional ``kora_*`` attributes of registered admins."""
    messages: list[checks.CheckMessage] = []
    for model, model_admin in registry.items():
        messages += _date_field_messages(model, type(model_admin))
        messages += _image_field_messages(model, type(model_admin))
        messages += _disabled_features_messages(type(model_admin))
        messages += _kpi_sum_messages(model, type(model_admin))
        messages += _dashboard_messages(type(model_admin))
    return messages


def _date_field_messages(model: type[Model], admin_class: type) -> list[checks.CheckMessage]:
    name = getattr(admin_class, "kora_date_field", None)
    if name is None:
        return []
    if isinstance(name, str) and date_override(model._meta.concrete_fields, name) is not None:
        return []
    return [
        checks.Error(
            f"kora_date_field = {name!r} is not a date field of {model._meta.label}; "
            "Kora falls back to automatic detection.",
            obj=admin_class,
            id="kora.E002",
        )
    ]


def _image_field_messages(model: type[Model], admin_class: type) -> list[checks.CheckMessage]:
    name = getattr(admin_class, ADMIN_FIELD, None)
    if name is None or name in image_fields(model._meta.concrete_fields):
        return []
    return [
        checks.Error(
            f"{ADMIN_FIELD} = {name!r} is not an ImageField of {model._meta.label}; "
            "Kora shows its first ImageField instead.",
            hint="Name an ImageField of the model, or set None to show no image.",
            obj=admin_class,
            id="kora.E005",
        )
    ]


def _disabled_features_messages(admin_class: type) -> list[checks.CheckMessage]:
    value = getattr(admin_class, "kora_disabled_features", ())
    known = set(default_registry().keys)
    valid = isinstance(value, (list, tuple, set, frozenset)) and all(
        isinstance(item, str) and item in known for item in value
    )
    if valid:
        return []
    return [
        checks.Warning(
            f"kora_disabled_features = {value!r} must be a list of known feature keys; "
            "it is ignored.",
            hint=f"Known features: {', '.join(sorted(known))}.",
            obj=admin_class,
            id="kora.W005",
        )
    ]


def _kpi_sum_messages(model: type[Model], admin_class: type) -> list[checks.CheckMessage]:
    value = getattr(admin_class, "kora_kpi_sum", ())
    numeric = set(numeric_fields(model._meta.concrete_fields))
    if isinstance(value, (list, tuple)) and all(name in numeric for name in value):
        return []
    return [
        checks.Error(
            f"kora_kpi_sum = {value!r} must be a list of numeric fields of "
            f"{model._meta.label}; invalid names are ignored.",
            hint=f"Numeric fields: {', '.join(sorted(numeric)) or 'none'}.",
            obj=admin_class,
            id="kora.E003",
        )
    ]


def _dashboard_messages(admin_class: type) -> list[checks.CheckMessage]:
    value = getattr(admin_class, "kora_dashboard", None)
    if value is None or isinstance(value, bool):
        return []
    return [
        checks.Error(
            f"kora_dashboard = {value!r} must be True, False or None; it is ignored.",
            obj=admin_class,
            id="kora.E004",
        )
    ]


def check_model_admins(
    app_configs: Sequence[AppConfig] | None = None, **kwargs: object
) -> list[checks.CheckMessage]:
    """Check the ``kora_*`` attributes of the admins registered on ``admin.site``."""
    if not apps.is_installed(ADMIN_APP):
        return []
    return model_admin_messages(compat.get_registry(admin.site))
