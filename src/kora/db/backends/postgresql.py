"""Row estimate from PostgreSQL statistics (``pg_class.reltuples``)."""

from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar

if TYPE_CHECKING:
    from django.db.backends.base.base import BaseDatabaseWrapper

# to_regclass() returns NULL for unknown names instead of raising.
_SQL = "SELECT reltuples::bigint, relkind FROM pg_class WHERE oid = to_regclass(%s)"


class PostgresCountStrategy:
    """Read the planner's row estimate, refreshed by ``ANALYZE`` / autovacuum."""

    uses_database: ClassVar[bool] = True

    def estimate(self, connection: BaseDatabaseWrapper, table: str) -> int | None:
        """Return the estimated row count of ``table``, or ``None`` without statistics.

        ``reltuples`` is ``-1`` for a table never analysed (PostgreSQL 14+); only plain
        tables (``relkind = 'r'``) are trusted, not partitioned parents or views.
        """
        with connection.cursor() as cursor:
            cursor.execute(_SQL, [connection.ops.quote_name(table)])
            row = cursor.fetchone()
        if row is None or row[1] != "r" or row[0] < 0:
            return None
        return int(row[0])
