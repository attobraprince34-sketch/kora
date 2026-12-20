"""Give date filters a "from ... to ..." form (``kora.filters.DateRangeListFilter``).

Only bare names in ``list_filter`` change, and only when Django would use its own
``DateFieldListFilter`` for them: a filter class chosen by the developer (or
registered by the project) is kept.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any, ClassVar

from django.contrib.admin.filters import DateFieldListFilter
from django.contrib.admin.utils import get_fields_from_path

from kora import compat
from kora.augment.base import AugmentContext, Feature, any_customised
from kora.filters import DateRangeListFilter

if TYPE_CHECKING:
    from django.contrib.admin import ModelAdmin
    from django.db.models import Model
    from django.http import HttpRequest

    _Base = ModelAdmin[Any]
else:
    _Base = object

logger = logging.getLogger("kora")


def upgrade_entry(model: type[Model], entry: Any) -> Any:  # noqa: ANN401 - list_filter entries are untyped
    """``(entry, DateRangeListFilter)`` for a bare date name Django would filter by date."""
    if not isinstance(entry, str):
        return entry
    try:
        field = get_fields_from_path(model, entry)[-1]
    except Exception:  # an invalid name is reported by Django's own checks
        return entry
    if compat.default_field_list_filter(field) is not DateFieldListFilter:
        return entry
    return (entry, DateRangeListFilter)


class DateRangeFilterMixin(_Base):
    """Swap Django's date filter for the range filter, per request."""

    _kora_internal = True

    def get_list_filter(self, request: HttpRequest) -> Any:  # noqa: ANN401 - Django's union
        """Return ``list_filter`` with date names upgraded; Django's value on error."""
        entries = super().get_list_filter(request)
        try:
            return [upgrade_entry(self.model, entry) for entry in entries]
        except Exception:
            logger.exception("Kora could not upgrade the date filters of %s.", self.model)
            return entries


class DateRangeFilterFeature(Feature):
    """Add :class:`DateRangeFilterMixin` to admins filtering on a date by its bare name."""

    key: ClassVar[str] = "date_range_filter"

    def applies(self, ctx: AugmentContext) -> bool:
        """Apply when a ``list_filter`` entry is upgraded and ``get_list_filter`` is kept."""
        if any_customised(ctx.admin_class, "get_list_filter"):
            return False
        entries = getattr(ctx.admin_class, "list_filter", ())
        return any(upgrade_entry(ctx.model, entry) is not entry for entry in entries)

    def mixin(self, ctx: AugmentContext) -> type:
        """Return :class:`DateRangeFilterMixin`."""
        return DateRangeFilterMixin
