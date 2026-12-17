"""Caching of widget payloads in Django's default cache.

A key holds everything the payload depends on: Kora's version, a generation
counter (bumped by :func:`invalidate`), the widget, the period, the current day,
time zone and language, and a *scope*. The scope is ``"global"`` when every
admin involved uses Django's own ``get_queryset``: all users allowed to see the
models then see the same rows. Otherwise it is the user, so row-level filtering
(multi-tenant admins) never leaks through the cache.

A failing cache backend never breaks the dashboard: the payload is computed.
"""

from __future__ import annotations

import hashlib
import logging
from typing import TYPE_CHECKING, Any, Final, TypeVar

from django.contrib.admin import ModelAdmin
from django.core.cache import cache
from django.utils import timezone
from django.utils.translation import get_language

from kora import __version__

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

    from django.http import HttpRequest

logger = logging.getLogger("kora")

T = TypeVar("T")

GENERATION_KEY: Final = f"kora:{__version__}:dashboard:generation"


def scope(request: HttpRequest, model_admins: Iterable[ModelAdmin[Any]]) -> str:
    """``"global"``, or ``"user:<pk>"`` if one admin customises ``get_queryset``."""
    for model_admin in model_admins:
        if type(model_admin).get_queryset is not ModelAdmin.get_queryset:
            return f"user:{request.user.pk}"
    return "global"


def _generation() -> int:
    value = cache.get(GENERATION_KEY, 0)
    return value if isinstance(value, int) else 0


def cache_key(*parts: object) -> str:
    """Build a versioned key, safe for every cache backend (fixed length, no spaces)."""
    context = (_generation(), timezone.get_current_timezone_name(), get_language(), *parts)
    digest = hashlib.sha256(repr(context).encode()).hexdigest()[:40]
    return f"kora:{__version__}:dashboard:{digest}"


def cached(parts: tuple[object, ...], ttl: int, compute: Callable[[], T]) -> T:
    """``compute()``, cached ``ttl`` seconds under the key built from ``parts``."""
    if ttl <= 0:
        return compute()
    try:
        key = cache_key(*parts)
        hit = cache.get(key)
    except Exception:
        logger.warning("Kora could not read the dashboard cache.", exc_info=True)
        return compute()
    if hit is not None:
        return hit  # type: ignore[no-any-return]  # stored by this function with type T
    value = compute()
    try:
        cache.set(key, value, ttl)
    except Exception:
        logger.warning("Kora could not write the dashboard cache.", exc_info=True)
    return value


def invalidate() -> None:
    """Make every cached dashboard payload stale (for example after an import)."""
    try:
        cache.incr(GENERATION_KEY)
    except ValueError:
        cache.set(GENERATION_KEY, 1, None)
