"""Backends without cheap statistics (SQLite, Oracle, third-party): no estimate."""

from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar

if TYPE_CHECKING:
    from django.db.backends.base.base import BaseDatabaseWrapper


class NoEstimateStrategy:
    """Never estimates, so callers fall back to a real ``COUNT(*)``."""

    uses_database: ClassVar[bool] = False

    def estimate(self, connection: BaseDatabaseWrapper, table: str) -> int | None:
        """Return ``None``."""
        return None
