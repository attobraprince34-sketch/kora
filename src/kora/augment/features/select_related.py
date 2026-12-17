"""Join the relations displayed in change lists, avoiding N+1 queries.

Django joins every non-null foreign key (up to 6.0) or only the plain foreign key
columns (6.1+) of ``list_display``. Kora passes the exact relation paths displayed,
including nullable keys and ``a__b`` lookups.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any, ClassVar

from kora.augment.base import AugmentContext, Feature, any_customised
from kora.introspection.relations import select_related_paths

if TYPE_CHECKING:
    from django.contrib.admin import ModelAdmin
    from django.http import HttpRequest

    _Base = ModelAdmin[Any]
else:
    _Base = object

logger = logging.getLogger("kora")


class SelectRelatedMixin(_Base):
    """Compute ``list_select_related`` from the displayed columns."""

    _kora_internal = True

    def get_list_select_related(self, request: HttpRequest) -> bool | list[str] | tuple[str, ...]:
        """Return the relation paths shown by ``list_display``; Django's value on error."""
        default = super().get_list_select_related(request)
        try:
            paths = select_related_paths(self.model, self.get_list_display(request))
        except Exception:
            logger.exception("Kora could not compute select_related for %s.", self.model)
            return default
        return paths or default


class SelectRelatedFeature(Feature):
    """Add :class:`SelectRelatedMixin` unless the developer controls select_related."""

    key: ClassVar[str] = "select_related"

    def applies(self, ctx: AugmentContext) -> bool:
        """Apply to models with foreign keys, unless select_related is customised."""
        return bool(ctx.profile.foreign_keys) and not any_customised(
            ctx.admin_class,
            "list_select_related",
            "get_list_select_related",
            "get_changelist",
            "get_changelist_instance",
        )

    def mixin(self, ctx: AugmentContext) -> type:
        """Return :class:`SelectRelatedMixin`."""
        return SelectRelatedMixin
