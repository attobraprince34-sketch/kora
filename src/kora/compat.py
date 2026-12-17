"""The only module allowed to know about Django versions and private Django APIs.

Every other Kora module must go through the helpers defined here, so that a change
in Django is handled in one place.
"""

from __future__ import annotations

from types import MappingProxyType
from typing import TYPE_CHECKING, Any, Final

import django

if TYPE_CHECKING:
    from collections.abc import Mapping

    from django.contrib.admin import AdminSite, ModelAdmin
    from django.db.models import Model

DJANGO_VERSION: Final[tuple[int, int]] = (django.VERSION[0], django.VERSION[1])


def get_registry(site: AdminSite) -> Mapping[type[Model], ModelAdmin[Any]]:
    """Return a read-only view of the models registered on ``site``.

    ``AdminSite._registry`` is a private API; this is the only place reading it.
    """
    return MappingProxyType(site._registry)


def replace_registered_admin(
    site: AdminSite, model: type[Model], model_admin: ModelAdmin[Any]
) -> None:
    """Replace the admin instance registered for ``model`` on ``site``.

    Raises ``KeyError`` if ``model`` is not registered: Kora only replaces, it
    never registers models on its own.
    """
    if model not in site._registry:
        raise KeyError(model)
    site._registry[model] = model_admin
