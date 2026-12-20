"""Row counting strategies selected by database vendor (ADR 0003)."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, ClassVar, Final, Protocol

from django.core.cache import cache
from django.db import DatabaseError, connections, transaction

from kora import __version__
from kora.db.backends.fallback import NoEstimateStrategy
from kora.db.backends.mysql import MySQLCountStrategy
from kora.db.backends.postgresql import PostgresCountStrategy

if TYPE_CHECKING:
    from django.db.backends.base.base import BaseDatabaseWrapper
    from django.db.models import Model

logger = logging.getLogger("kora")

ROW_COUNT_CACHE_TTL: Final = 3600
"""Seconds an approximate row count is cached (used for widget decisions)."""
ESTIMATE_CACHE_TTL: Final = 60
"""Seconds a catalog estimate is cached: a change list reads it up to three times."""
_NO_ESTIMATE: Final = -1


class CountStrategy(Protocol):
    """Cheap row estimate for one database vendor."""

    uses_database: ClassVar[bool]

    def estimate(self, connection: BaseDatabaseWrapper, table: str) -> int | None:
        """Return the estimated number of rows of ``table``, or ``None``."""
        ...


_STRATEGIES: Final[dict[str, CountStrategy]] = {
    "postgresql": PostgresCountStrategy(),
    "mysql": MySQLCountStrategy(),  # Django uses this vendor for MariaDB too
}


def strategy_for(vendor: str) -> CountStrategy:
    """Return the strategy of ``vendor`` (``connection.vendor``)."""
    return _STRATEGIES.get(vendor, NoEstimateStrategy())


def estimate_rows(model: type[Model], using: str) -> int | None:
    """Estimated row count of ``model``'s table on database ``using``; never raises.

    The catalog query runs in a savepoint so that a failure cannot break the
    caller's transaction (PostgreSQL aborts a transaction on any error). Its result
    is cached ``ESTIMATE_CACHE_TTL`` seconds; a failure is not cached.
    """
    connection = connections[using]
    strategy = strategy_for(connection.vendor)
    if not strategy.uses_database:
        return None
    key = f"kora:{__version__}:estimate:{using}:{model._meta.db_table}"
    cached = cache.get(key)
    if isinstance(cached, int):
        return None if cached == _NO_ESTIMATE else cached
    try:
        with transaction.atomic(using=using):
            estimate = strategy.estimate(connection, model._meta.db_table)
    except DatabaseError:
        logger.warning("Kora could not estimate rows of %s.", model._meta.label, exc_info=True)
        return None
    cache.set(key, _NO_ESTIMATE if estimate is None else estimate, ESTIMATE_CACHE_TTL)
    return estimate


def approximate_count(model: type[Model], using: str) -> int:
    """Estimate if available, else a real count; cached ``ROW_COUNT_CACHE_TTL`` seconds."""
    key = f"kora:{__version__}:rows:{using}:{model._meta.label_lower}"
    cached = cache.get(key)
    if isinstance(cached, int):
        return cached
    value = estimate_rows(model, using)
    if value is None:
        value = model._base_manager.using(using).count()
    cache.set(key, value, ROW_COUNT_CACHE_TTL)
    return value
