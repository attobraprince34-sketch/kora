"""Row estimate from MySQL / MariaDB ``information_schema.TABLES.TABLE_ROWS``."""

from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar

if TYPE_CHECKING:
    from django.db.backends.base.base import BaseDatabaseWrapper

_SQL = (
    "SELECT TABLE_ROWS FROM information_schema.TABLES "
    "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s AND TABLE_TYPE = 'BASE TABLE'"
)


class MySQLCountStrategy:
    """Read InnoDB's table statistics (approximate, may be off by 40 % or more)."""

    uses_database: ClassVar[bool] = True

    def estimate(self, connection: BaseDatabaseWrapper, table: str) -> int | None:
        """Return the estimated row count of ``table``, or ``None`` if unknown."""
        with connection.cursor() as cursor:
            cursor.execute(_SQL, [table])
            row = cursor.fetchone()
        if row is None or row[0] is None:
            return None
        return int(row[0])
