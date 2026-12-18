"""Building blocks of the augmentation engine: context, ``Feature`` and customisation test."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, ClassVar

from django.contrib.admin.options import BaseModelAdmin, ModelAdmin

if TYPE_CHECKING:
    from django.contrib.admin import AdminSite
    from django.db.models import Model

    from kora.conf import KoraSettings
    from kora.introspection import ModelProfile

    AdminClass = type[ModelAdmin[Any]]

_DJANGO_BASES: frozenset[type] = frozenset({ModelAdmin, BaseModelAdmin, object})

KORA_INTERNAL = "_kora_internal"
"""Class attribute marking Kora's own mixins and generated subclasses."""


@dataclass(frozen=True)
class AugmentContext:
    """Everything a feature may look at to decide what to contribute."""

    model: type[Model]
    admin_class: AdminClass
    profile: ModelProfile
    settings: KoraSettings
    site: AdminSite


def is_customised(admin_class: type, name: str) -> bool:
    """Whether ``name`` is defined by the developer rather than by Django or Kora.

    The first class of the MRO defining ``name`` wins (that is the definition Python
    uses). Kora's own classes are skipped, so re-augmentation is stable.
    """
    for klass in admin_class.__mro__:
        if klass.__dict__.get(KORA_INTERNAL, False):
            continue
        if name in klass.__dict__:
            return klass not in _DJANGO_BASES
    return False


def any_customised(admin_class: type, *names: str) -> bool:
    """Whether at least one of ``names`` is customised (see :func:`is_customised`)."""
    return any(is_customised(admin_class, name) for name in names)


def admin_disabled_features(admin_class: type) -> frozenset[str]:
    """Read ``kora_disabled_features``; an invalid value disables nothing (see kora.W005)."""
    value = getattr(admin_class, "kora_disabled_features", ())
    if isinstance(value, (list, tuple, set, frozenset)) and all(isinstance(v, str) for v in value):
        return frozenset(value)
    return frozenset()


class Feature(ABC):
    """One improvement Kora can bring to a ``ModelAdmin``.

    A feature contributes a mixin (placed before the original admin class in the
    generated subclass) and/or class attributes. It must only touch what
    :func:`is_customised` reports as not customised.
    """

    key: ClassVar[str]

    @abstractmethod
    def applies(self, ctx: AugmentContext) -> bool:
        """Tell whether this feature should be added to the admin described by ``ctx``."""

    def mixin(self, ctx: AugmentContext) -> type | None:
        """Return the mixin class to insert, if any."""
        return None

    def attrs(self, ctx: AugmentContext) -> dict[str, Any]:
        """Return class attributes to set on the generated subclass."""
        return {}
