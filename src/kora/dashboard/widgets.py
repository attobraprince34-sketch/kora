"""Widget specifications: what the dashboard shows, independent of any data.

A :class:`WidgetSpec` is immutable and serialisable. Its ``id`` is only a lookup
key: the widget endpoint rebuilds the specs allowed for the current request and
serves an id only if it is one of them (an id is never a capability).
"""

from __future__ import annotations

import enum
from dataclasses import dataclass
from typing import Final

RANGES: Final = (7, 30, 90)
"""Periods, in days, offered by the dashboard (the only values the endpoint accepts)."""

DEFAULT_RANGE: Final = 30
MAX_KPIS: Final = 4
MAX_DISTRIBUTIONS: Final = 2
MAX_TOP_LISTS: Final = 1
MAX_SERIES: Final = 4
TOP_SIZE: Final = 5
DISTRIBUTION_SIZE: Final = 5
ACTIVITY_SIZE: Final = 10


class WidgetKind(enum.Enum):
    """The kinds of widget, in page order."""

    KPI = "kpi"
    TIMESERIES = "timeseries"
    DISTRIBUTION = "distribution"
    TOP = "top"
    ACTIVITY = "activity"


@dataclass(frozen=True)
class WidgetSpec:
    """One dashboard widget.

    ``models`` are model labels (``app_label.ModelName``): one for a KPI, a
    distribution or a top list, up to :data:`MAX_SERIES` for the time series, none
    for the activity feed. ``field`` is the summed field of a KPI (empty: row
    count), the grouped field of a distribution or the foreign key of a top list.
    ``key`` names a registered custom widget (:mod:`kora.dashboard.custom`), whose
    data may ignore the period (``ranged``).
    """

    kind: WidgetKind
    title: str
    models: tuple[str, ...] = ()
    field: str = ""
    key: str = ""
    ranged: bool = True

    @property
    def id(self) -> str:
        """Stable identifier, safe in a URL: ``kind[.app_label.model][.field]``."""
        if self.key:
            return f"custom.{self.key}"
        parts = [self.kind.value, *(label.lower() for label in self.models[:1])]
        if self.field:
            parts.append(self.field)
        return ".".join(parts)

    @property
    def uses_range(self) -> bool:
        """Whether the data depends on the selected period."""
        return self.kind is not WidgetKind.ACTIVITY and self.ranged


@dataclass(frozen=True)
class DashboardLayout:
    """Every widget of the dashboard, grouped by row."""

    kpis: tuple[WidgetSpec, ...] = ()
    timeseries: WidgetSpec | None = None
    distributions: tuple[WidgetSpec, ...] = ()
    top_lists: tuple[WidgetSpec, ...] = ()
    activity: WidgetSpec | None = None
    custom: tuple[WidgetSpec, ...] = ()

    @property
    def custom_kpis(self) -> tuple[WidgetSpec, ...]:
        """Custom widgets shown with the KPI cards."""
        return tuple(w for w in self.custom if w.kind is WidgetKind.KPI)

    @property
    def custom_cards(self) -> tuple[WidgetSpec, ...]:
        """Custom widgets shown in the grid, before the activity feed."""
        return tuple(w for w in self.custom if w.kind is not WidgetKind.KPI)

    @property
    def widgets(self) -> tuple[WidgetSpec, ...]:
        """All widgets, in page order."""
        main = (self.timeseries,) if self.timeseries else ()
        feed = (self.activity,) if self.activity else ()
        return (
            *self.kpis,
            *self.custom_kpis,
            *main,
            *self.distributions,
            *self.top_lists,
            *self.custom_cards,
            *feed,
        )

    def find(self, widget_id: str) -> WidgetSpec | None:
        """Return the widget whose id is ``widget_id``, if this layout has it."""
        return next((w for w in self.widgets if w.id == widget_id), None)
