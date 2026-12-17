"""Avoid ``COUNT(*)`` on large tables in change lists (ADR 0003)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, ClassVar

from django.db import router

from kora.augment.base import AugmentContext, Feature, any_customised, is_customised
from kora.conf import get_settings
from kora.db.counting import estimate_rows
from kora.paginator import EstimatedCountPaginator

if TYPE_CHECKING:
    from django.contrib.admin import ModelAdmin

    _Base = ModelAdmin[Any]
else:
    _Base = object


class FullCountMixin(_Base):
    """Skip the extra unfiltered count ("N results (M total)") on large tables.

    Django runs ``root_queryset.count()`` on every change list while
    ``show_full_result_count`` is true; it is a full table scan on PostgreSQL.
    """

    _kora_internal = True

    @property
    def show_full_result_count(self) -> bool:
        """Return ``False`` when the table's estimated size reaches the threshold."""
        estimate = estimate_rows(self.model, router.db_for_read(self.model))
        return estimate is None or estimate < get_settings().estimated_count_threshold

    @show_full_result_count.setter
    def show_full_result_count(self, value: bool) -> None:
        """Refuse silent changes: the developer should set it on their class."""
        message = "Set show_full_result_count on the ModelAdmin class to customise it."
        raise AttributeError(message)


class EstimatedCountFeature(Feature):
    """Use :class:`EstimatedCountPaginator`, and skip the full count on large tables."""

    key: ClassVar[str] = "estimated_count"

    def applies(self, ctx: AugmentContext) -> bool:
        """Apply unless the developer chose their own paginator."""
        return not any_customised(ctx.admin_class, "paginator", "get_paginator")

    def mixin(self, ctx: AugmentContext) -> type | None:
        """Return :class:`FullCountMixin` unless ``show_full_result_count`` is customised."""
        if is_customised(ctx.admin_class, "show_full_result_count"):
            return None
        return FullCountMixin

    def attrs(self, ctx: AugmentContext) -> dict[str, Any]:
        """Set the paginator class."""
        return {"paginator": EstimatedCountPaginator}
