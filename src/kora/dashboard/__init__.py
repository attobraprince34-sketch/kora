"""The admin index dashboard: widget selection, aggregations, caching and custom widgets."""

from kora.dashboard.cache import invalidate
from kora.dashboard.custom import (
    DistributionWidget,
    Kpi,
    KpiWidget,
    ListWidget,
    Row,
    Widget,
    register,
    unregister,
)
from kora.dashboard.queries import Period
from kora.dashboard.service import DashboardView, WidgetView, dashboard_view, widget_payload
from kora.dashboard.widgets import DEFAULT_RANGE, RANGES

__all__ = [
    "DEFAULT_RANGE",
    "RANGES",
    "DashboardView",
    "DistributionWidget",
    "Kpi",
    "KpiWidget",
    "ListWidget",
    "Period",
    "Row",
    "Widget",
    "WidgetView",
    "dashboard_view",
    "invalidate",
    "register",
    "unregister",
    "widget_payload",
]
