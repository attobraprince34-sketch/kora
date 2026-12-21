"""A quick look at an object: the fields of its change form, as plain text.

The fields are those the admin shows for this object (``get_fieldsets``), read
with Django's own helpers (``lookup_field``, ``display_for_field``), so admin
methods listed in ``readonly_fields`` are shown as on the change page. Values
are plain text (tags stripped); fields whose name looks secret are left out.

The object's image (ADR 0019) is shown above the fields when the form shows its
image field, or when the admin gives an image with ``kora_image_url``.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Final

from django.contrib.admin.utils import (
    display_for_field,
    display_for_value,
    flatten_fieldsets,
    label_for_field,
    lookup_field,
    quote,
)
from django.db import models
from django.urls import NoReverseMatch, reverse
from django.utils.html import strip_tags
from django.utils.text import capfirst
from django.utils.translation import gettext

from kora.images import ADMIN_URL_HOOK, chosen_image_field, image_url
from kora.introspection import get_profile

if TYPE_CHECKING:
    from django.contrib.admin import AdminSite, ModelAdmin
    from django.db.models import Model
    from django.http import HttpRequest

logger = logging.getLogger("kora")

MAX_FIELDS: Final = 40
MAX_RELATED: Final = 10
"""Many-to-many values shown, at most."""
SECRET: Final = re.compile(r"API|TOKEN|KEY|SECRET|PASS|SIGNATURE", re.IGNORECASE)
"""Field names left out, as in Django's error reports (``SafeExceptionReporterFilter``)."""


@dataclass(frozen=True)
class PeekField:
    """One line: a label and its value as text."""

    label: str
    value: str


@dataclass(frozen=True)
class Peek:
    """The object's name, its fields and the URL of its change page."""

    title: str
    fields: tuple[PeekField, ...]
    url: str
    image: str | None = None


def _text(field: models.Field[Any, Any] | None, attr: Any, value: Any, empty: str) -> str:  # noqa: ANN401 - Django's untyped lookups
    if isinstance(value, bool) or (field is None and getattr(attr, "boolean", False)):
        return gettext("Unknown") if value is None else gettext("Yes") if value else gettext("No")
    if isinstance(field, models.ManyToManyField):
        names = [str(item) for item in value.all()[: MAX_RELATED + 1]]
        shown = ", ".join(names[:MAX_RELATED])
        return f"{shown}, …" if len(names) > MAX_RELATED else shown or empty
    shown = (
        display_for_value(value, empty)
        if field is None
        else display_for_field(value, field, empty)
    )
    return strip_tags(str(shown))


def _field(name: str, obj: Model, model_admin: ModelAdmin[Any]) -> PeekField | None:
    if SECRET.search(name):
        return None
    try:
        field, attr, value = lookup_field(name, obj, model_admin)
        label = str(label_for_field(name, type(obj), model_admin))
        return PeekField(
            str(capfirst(label)), _text(field, attr, value, model_admin.get_empty_value_display())
        )
    except Exception:
        # Like the change page: a field that cannot be read must not hide the others.
        logger.exception("Kora could not show %s of %s.", name, obj._meta.label)
        return None


def _change_url(site: AdminSite, obj: Model) -> str:
    name = f"{site.name}:{obj._meta.app_label}_{obj._meta.model_name}_change"
    try:
        return reverse(name, args=[quote(obj.pk)], current_app=site.name)
    except NoReverseMatch:
        return ""


def peek(request: HttpRequest, site: AdminSite, model_admin: ModelAdmin[Any], obj: Model) -> Peek:
    """Build the quick look at ``obj``; the caller has checked the view permission."""
    names = flatten_fieldsets(model_admin.get_fieldsets(request, obj))
    fields = [_field(name, obj, model_admin) for name in names[:MAX_FIELDS]]
    return Peek(
        str(obj),
        tuple(field for field in fields if field),
        _change_url(site, obj),
        _image(model_admin, obj, names),
    )


def _image(model_admin: ModelAdmin[Any], obj: Model, names: list[str]) -> str | None:
    """Return the object's image, unless the admin hides its field from the form."""
    field = chosen_image_field(type(model_admin), get_profile(type(obj)).image_fields)
    if field is None:
        return None
    if field not in names and not callable(getattr(model_admin, ADMIN_URL_HOOK, None)):
        return None
    return image_url(model_admin, obj, field)
