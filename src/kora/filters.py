"""List filters Kora adds to the change lists (also usable explicitly in ``list_filter``)."""

from __future__ import annotations

import datetime
from typing import TYPE_CHECKING, Any

from django.conf import settings
from django.contrib.admin.filters import DateFieldListFilter
from django.contrib.admin.options import IncorrectLookupParameters
from django.contrib.admin.views.main import ERROR_FLAG, PAGE_VAR
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from kora import compat

if TYPE_CHECKING:
    from collections.abc import Iterator

    from django.contrib.admin.views.main import ChangeList
    from django.db.models import QuerySet
    from django.http import HttpRequest

ISO_DATE_LENGTH = len("2025-01-31")


def _iso_date(value: object) -> datetime.date | None:
    """``value`` as a date when it is exactly ``YYYY-MM-DD``, else ``None``."""
    if not isinstance(value, str) or len(value) != ISO_DATE_LENGTH:
        return None
    try:
        return datetime.date.fromisoformat(value)
    except ValueError:
        return None


class DateRangeListFilter(DateFieldListFilter):
    """Django's date filter (same shortcuts and URLs) plus a "from ... to ..." form.

    The form sends ``<field>__gte`` (first day) and ``<field>__to`` (last day,
    included); Django's own links keep using ``<field>__gte`` / ``<field>__lt``, so
    bookmarked URLs keep working. Dates are read in the current time zone.
    """

    template = "kora/filters/date_range.html"

    def __init__(  # noqa: PLR0913, PLR0917 - mirrors Django's signature
        self,
        field: models.Field[Any, Any],
        request: HttpRequest,
        params: dict[str, Any],
        model: type[models.Model],
        model_admin: Any,  # noqa: ANN401 - mirrors Django's signature
        field_path: str,
    ) -> None:
        """Declare the ``<field>__to`` parameter, then build Django's date filter."""
        self.lookup_kwarg_to = f"{field_path}__to"
        super().__init__(field, request, params, model, model_admin, field_path)

    def expected_parameters(self) -> list[str | None]:
        """Django's parameters plus ``<field>__to``."""
        return [*super().expected_parameters(), self.lookup_kwarg_to]

    def _bound(self, value: object, *, next_day: bool = False) -> object:
        """Return a lower or upper bound for the field: a date, or an aware datetime."""
        day = _iso_date(value)
        if day is None:
            if next_day:
                message = f"{self.lookup_kwarg_to} expects a YYYY-MM-DD date."
                raise ValueError(message)
            return self.field.to_python(value)
        if next_day:
            day += datetime.timedelta(days=1)
        if not isinstance(self.field, models.DateTimeField):
            return day
        midnight = datetime.datetime.combine(day, datetime.time.min)
        return timezone.make_aware(midnight) if settings.USE_TZ else midnight

    def _lookups(self) -> dict[str, object]:
        values = {key: compat.last_value(value) for key, value in self.used_parameters.items()}
        values = {key: value for key, value in values.items() if value not in ("", None)}
        lookups: dict[str, object] = {}
        if self.lookup_kwarg_since in values:
            lookups[self.lookup_kwarg_since] = self._bound(values.pop(self.lookup_kwarg_since))
        if self.lookup_kwarg_until in values:
            lookups[self.lookup_kwarg_until] = self._bound(values.pop(self.lookup_kwarg_until))
        if self.lookup_kwarg_to in values:
            bound = self._bound(values.pop(self.lookup_kwarg_to), next_day=True)
            lookups[self.lookup_kwarg_until] = bound
        lookups.update(values)  # ``__isnull``, already a boolean
        return lookups

    def queryset(self, request: HttpRequest, queryset: QuerySet[Any]) -> QuerySet[Any]:
        """Filter on the range; a malformed date shows Django's "incorrect lookup" page."""
        try:
            return queryset.filter(**self._lookups())
        except (ValueError, ValidationError, OverflowError) as error:
            raise IncorrectLookupParameters(error) from error

    def _shown_range(self) -> tuple[str, str]:
        """Return the range to show in the form, also after a shortcut link was followed."""
        params = {key: compat.last_value(value) for key, value in self.date_params.items()}
        since = _iso_date(str(params.get(self.lookup_kwarg_since, ""))[:ISO_DATE_LENGTH])
        until = _iso_date(params.get(self.lookup_kwarg_to))
        if until is None:
            before = _iso_date(str(params.get(self.lookup_kwarg_until, ""))[:ISO_DATE_LENGTH])
            until = before - datetime.timedelta(days=1) if before else None
        return (since.isoformat() if since else "", until.isoformat() if until else "")

    def _kept_parameters(self, changelist: ChangeList) -> list[tuple[str, str]]:
        """Return the other parameters of the page (filters, search, ordering)."""
        kept: list[tuple[str, str]] = []
        for name, value in changelist.params.items():
            if name.startswith(self.field_generic) or name in (PAGE_VAR, ERROR_FLAG):
                continue
            values = value if isinstance(value, list) else [value]
            kept.extend((name, str(item)) for item in values)
        return kept

    def choices(self, changelist: ChangeList) -> Iterator[Any]:
        """Django's shortcut links, then the range form (marked ``kora_range``)."""
        yield from super().choices(changelist)
        since, until = self._shown_range()
        yield {
            "kora_range": True,
            "selected": False,
            "query_string": "",
            "display": "",
            "hidden": self._kept_parameters(changelist),
            "since_name": self.lookup_kwarg_since,
            "to_name": self.lookup_kwarg_to,
            "since": since,
            "to": until,
        }
