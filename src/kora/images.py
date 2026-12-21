"""The image Kora shows for an object: which field, and a URL safe to put in ``src``.

Kora never resizes images (no dependency): it shows the stored file, small and
lazily loaded, unless the admin gives a lighter URL with ``kora_image_url(obj)``.
See ADR 0019.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any, Final
from urllib.parse import urlsplit

from django.db.models.fields.files import FieldFile
from django.utils.html import format_html

if TYPE_CHECKING:
    from django.contrib.admin import ModelAdmin
    from django.db.models import Model

logger = logging.getLogger("kora")

ADMIN_FIELD: Final = "kora_image_field"
"""``ModelAdmin`` attribute naming the image field to show; ``None`` shows none."""

ADMIN_URL_HOOK: Final = "kora_image_url"
"""Optional ``ModelAdmin`` method ``kora_image_url(obj) -> str | None``."""

SAFE_SCHEMES: Final = frozenset({"", "http", "https"})

THUMBNAIL_SIZE: Final = 40
"""Width and height of a list thumbnail, in CSS pixels."""

_UNSET: Final = object()


def chosen_image_field(admin_class: type, image_fields: tuple[str, ...]) -> str | None:
    """Return the image field to show for an admin, among the model's ``image_fields``.

    ``kora_image_field = None`` shows none; a name that is not an image field of the
    model is ignored (system check ``kora.E005``) and the first image field is used.
    """
    choice = getattr(admin_class, ADMIN_FIELD, _UNSET)
    if choice is None:
        return None
    if isinstance(choice, str) and choice in image_fields:
        return choice
    return image_fields[0] if image_fields else None


def is_safe_url(url: str) -> bool:
    """Whether ``url`` is relative or ``http(s)``: never ``javascript:`` or ``data:``."""
    try:
        return urlsplit(url).scheme.lower() in SAFE_SCHEMES
    except ValueError:
        return False


def _stored_url(obj: Model, field_name: str) -> str | None:
    file = getattr(obj, field_name)
    return str(file.url) if file else None


def file_url(file: object) -> str | None:
    """Return the safe URL of a stored file (a ``FieldFile``), or ``None``.

    ``None`` for anything else (an upload being validated, an empty value), for an
    unsafe URL, and when the storage fails (logged).
    """
    if not isinstance(file, FieldFile) or not file:
        return None
    try:
        url = str(file.url)
    except Exception:
        logger.exception("Kora could not read the URL of the file %r.", file.name)
        return None
    return url if is_safe_url(url) else None


def image_url(model_admin: ModelAdmin[Any], obj: Model, field_name: str) -> str | None:
    """Return the URL of ``obj``'s image, or ``None`` when there is none or it is unsafe.

    Never raises: a storage error is logged and the object is shown without image.
    """
    try:
        hook = getattr(model_admin, ADMIN_URL_HOOK, None)
        url = hook(obj) if callable(hook) else _stored_url(obj, field_name)
    except Exception:
        logger.exception("Kora could not read the image of %s.", obj._meta.label)
        return None
    if not url:
        return None
    if not isinstance(url, str) or not is_safe_url(url):
        logger.warning("Kora ignored an unsafe image URL for %s.", obj._meta.label)
        return None
    return url


def thumbnail_html(model_admin: ModelAdmin[Any], obj: Model, field_name: str) -> str:
    """Return the ``<img>`` of a list row, or the admin's empty value."""
    url = image_url(model_admin, obj, field_name)
    if url is None:
        return str(model_admin.get_empty_value_display())
    return format_html(
        '<img class="kora-thumb" src="{}" alt="" width="{}" height="{}" loading="lazy"'
        ' decoding="async">',
        url,
        THUMBNAIL_SIZE,
        THUMBNAIL_SIZE,
    )
