"""Paginator using a cheap row estimate for large unfiltered tables (ADR 0003)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from django.core.paginator import Paginator
from django.db.models import QuerySet
from django.utils.functional import cached_property

from kora import compat
from kora.conf import get_settings
from kora.db.counting import estimate_rows

if TYPE_CHECKING:
    _PaginatorBase = Paginator[Any]
else:
    _PaginatorBase = Paginator  # not subscriptable at runtime


class EstimatedCountPaginator(_PaginatorBase):
    """Use the database's row estimate instead of ``COUNT(*)`` when it is safe.

    Safe means: the object list is an unfiltered queryset (see
    :func:`kora.compat.queryset_is_unfiltered`) and the estimate reaches
    ``KORA["estimated_count_threshold"]``. ``is_estimated`` tells templates to
    display "≈".
    """

    is_estimated: bool = False

    @cached_property
    def count(self) -> int:
        """Return the estimate when safe, else the exact count."""
        estimate = self._estimate()
        if estimate is not None:
            self.is_estimated = True
            return estimate
        exact: int = super().count
        return exact

    def _estimate(self) -> int | None:
        object_list: Any = self.object_list
        if not isinstance(object_list, QuerySet) or not compat.queryset_is_unfiltered(object_list):
            return None
        estimate = estimate_rows(object_list.model, object_list.db)
        if estimate is None or estimate < get_settings().estimated_count_threshold:
            return None
        return estimate
