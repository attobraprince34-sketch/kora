"""Bring the large foreign key widgets of ``fk_autocomplete`` to inlines (ADR 0006).

Inlines are not registered on the admin site, so the engine never sees them. The
parent admin's ``get_inlines`` returns, for each eligible inline class, a generated
``Kora<Inline>(FkAutocompleteMixin, Inline)`` subclass; Django then instantiates and
permission-checks it exactly as it would the original.
"""

from __future__ import annotations

import logging
import types
from typing import TYPE_CHECKING, Any, ClassVar, cast

from kora.augment.base import (
    KORA_INTERNAL,
    AugmentContext,
    Feature,
    admin_disabled_features,
    is_customised,
)
from kora.augment.features.fk_autocomplete import FkAutocompleteMixin
from kora.introspection import get_profile

if TYPE_CHECKING:
    from django.contrib.admin import ModelAdmin
    from django.contrib.admin.options import InlineModelAdmin
    from django.db.models import Model
    from django.http import HttpRequest

    _Base = ModelAdmin[Any]
    InlineClass = type[InlineModelAdmin[Any, Any]]
else:
    _Base = object

logger = logging.getLogger("kora")

FEATURE_KEYS = frozenset({"fk_autocomplete", "inline_fk_autocomplete"})
_SUBCLASSES: dict[type, Any] = {}


def _eligible(inline_class: type) -> bool:
    model: type[Model] | None = getattr(inline_class, "model", None)
    return (
        model is not None
        and not issubclass(inline_class, FkAutocompleteMixin)
        and getattr(inline_class, "kora_enabled", True) is not False
        and not admin_disabled_features(inline_class) & FEATURE_KEYS
        and not is_customised(inline_class, "formfield_for_foreignkey")
        and bool(get_profile(model).foreign_keys)
    )


def kora_inline_subclass(mixin: type, inline_class: InlineClass) -> InlineClass:
    """Return ``Kora<Inline>(mixin, inline_class)``.

    ``inline_class`` may already be Kora's (another feature wrapped it): the result
    keeps the developer's class as ``kora_original_class`` and its name.
    """
    original = getattr(inline_class, "kora_original_class", inline_class)
    return cast(
        "InlineClass",
        types.new_class(
            f"Kora{original.__name__}",
            (mixin, inline_class),
            exec_body=lambda ns: ns.update(
                {
                    "__module__": original.__module__,
                    "__qualname__": f"Kora{original.__qualname__}",
                    KORA_INTERNAL: True,
                    "kora_original_class": original,
                }
            ),
        ),
    )


def augmented_inline(inline_class: InlineClass) -> InlineClass:
    """Return ``Kora<Inline>`` for an eligible inline class, else the class itself."""
    cached: InlineClass | None = _SUBCLASSES.get(inline_class)
    if cached is not None:
        return cached
    result = inline_class
    try:
        if _eligible(inline_class):
            result = kora_inline_subclass(FkAutocompleteMixin, inline_class)
    except Exception:
        logger.exception("Kora could not augment the inline %s.", inline_class.__qualname__)
    _SUBCLASSES[inline_class] = result
    return result


class InlineFkAutocompleteMixin(_Base):
    """Serve augmented inline classes from ``get_inlines``."""

    _kora_internal = True

    def get_inlines(self, request: HttpRequest, obj: Model | None) -> list[InlineClass]:
        """Django's inlines, each replaced by its Kora subclass when eligible."""
        return [augmented_inline(inline) for inline in super().get_inlines(request, obj)]


class InlineFkAutocompleteFeature(Feature):
    """Add :class:`InlineFkAutocompleteMixin` to admins that declare inlines."""

    key: ClassVar[str] = "inline_fk_autocomplete"

    def applies(self, ctx: AugmentContext) -> bool:
        """Apply when there are inlines, ``get_inlines`` is Django's, FK widgets are on."""
        return (
            bool(getattr(ctx.admin_class, "inlines", ()))
            and "fk_autocomplete" not in ctx.settings.disabled_features
            and not is_customised(ctx.admin_class, "get_inlines")
        )

    def mixin(self, ctx: AugmentContext) -> type:
        """Return :class:`InlineFkAutocompleteMixin`."""
        return InlineFkAutocompleteMixin
