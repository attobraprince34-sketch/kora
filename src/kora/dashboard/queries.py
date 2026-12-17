"""ORM aggregations behind the widgets. Every function takes the admin's queryset.

Callers always pass ``model_admin.get_queryset(request)``, so row-level filtering
done by the project is honoured. Days are calendar days in the current time zone
(``TruncDate`` with ``tzinfo``); on MySQL this needs the time zone tables, as for
any Django date lookup with ``USE_TZ = True``.
"""

from __future__ import annotations

import datetime
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Final

from django.conf import settings
from django.db.models import Count, F, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone

if TYPE_CHECKING:
    from collections.abc import Iterable
    from decimal import Decimal

    from django.db.models import Expression, QuerySet

    from kora.introspection import DateFieldInfo

    Number = int | float | Decimal

MAX_GROUPS: Final = 100
"""Upper bound on the groups fetched by a distribution (choices are few)."""


def today() -> datetime.date:
    """Return the current date in the current time zone."""
    return timezone.localdate() if settings.USE_TZ else datetime.date.today()


@dataclass(frozen=True)
class Period:
    """The last ``days`` days up to ``end`` included, and the ``days`` before them."""

    days: int
    end: datetime.date

    @property
    def start(self) -> datetime.date:
        """First day of the period."""
        return self.end - datetime.timedelta(days=self.days - 1)

    @property
    def previous_start(self) -> datetime.date:
        """First day of the previous period, of the same length."""
        return self.start - datetime.timedelta(days=self.days)

    def dates(self) -> list[datetime.date]:
        """Every day of the period, oldest first."""
        return [self.start + datetime.timedelta(days=n) for n in range(self.days)]


def _bound(date_field: DateFieldInfo, day: datetime.date) -> datetime.date | datetime.datetime:
    """Return the first instant of ``day``, typed for ``date_field``."""
    if not date_field.has_time:
        return day
    moment = datetime.datetime.combine(day, datetime.time.min)
    return timezone.make_aware(moment) if settings.USE_TZ else moment


def _day(date_field: DateFieldInfo) -> Expression | F:
    if not date_field.has_time:
        return F(date_field.name)
    tzinfo = timezone.get_current_timezone() if settings.USE_TZ else None
    return TruncDate(date_field.name, tzinfo=tzinfo)


def in_days(
    queryset: QuerySet[Any], date_field: DateFieldInfo, first: datetime.date, last: datetime.date
) -> QuerySet[Any]:
    """Rows whose reference date falls between ``first`` and ``last`` (included)."""
    after_last = last + datetime.timedelta(days=1)
    return queryset.filter(
        **{
            f"{date_field.name}__gte": _bound(date_field, first),
            f"{date_field.name}__lt": _bound(date_field, after_last),
        }
    )


def _aggregate(sum_field: str) -> Count | Sum:
    return Sum(sum_field) if sum_field else Count("pk")


def _as_date(value: object) -> datetime.date | None:
    if isinstance(value, datetime.datetime):
        return value.date()
    return value if isinstance(value, datetime.date) else None


def daily_values(
    queryset: QuerySet[Any],
    date_field: DateFieldInfo,
    first: datetime.date,
    last: datetime.date,
    sum_field: str = "",
) -> dict[datetime.date, Number]:
    """Rows per day (or the sum of ``sum_field`` per day), days without rows omitted."""
    rows = (
        in_days(queryset, date_field, first, last)
        .order_by()
        .annotate(kora_day=_day(date_field))
        .values("kora_day")
        .annotate(kora_value=_aggregate(sum_field))
    )
    values: dict[datetime.date, Number] = {}
    for row in rows:
        day = _as_date(row["kora_day"])
        # NULL days: MySQL without time zone tables cannot convert (Django's own caveat).
        if day is not None and row["kora_value"] is not None:
            values[day] = values.get(day, 0) + row["kora_value"]
    return values


def total(queryset: QuerySet[Any], sum_field: str = "") -> Number:
    """Row count, or the sum of ``sum_field`` (0 when there is no row)."""
    if not sum_field:
        return queryset.count()
    value: Number | None = queryset.order_by().aggregate(kora_total=Sum(sum_field))["kora_total"]
    return value or 0


def group_counts(
    queryset: QuerySet[Any], field: str, limit: int = MAX_GROUPS
) -> list[tuple[Any, int]]:
    """``(value, rows)`` pairs for ``field``, largest first, at most ``limit``."""
    rows = (
        queryset.order_by()
        .values(field)
        .annotate(kora_count=Count("pk"))
        .order_by("-kora_count", field)[:limit]
    )
    return [(row[field], row["kora_count"]) for row in rows]


def top_values(queryset: QuerySet[Any], field: str, limit: int) -> list[tuple[Any, int]]:
    """Return the ``limit`` most frequent non-null values of ``field`` (a foreign key)."""
    return group_counts(queryset.filter(**{f"{field}__isnull": False}), field, limit)


def fill_days(values: dict[datetime.date, Number], days: Iterable[datetime.date]) -> list[Number]:
    """Values aligned on ``days``, 0 for days without rows."""
    return [values.get(day, 0) for day in days]
