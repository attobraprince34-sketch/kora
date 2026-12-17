"""The admin index dashboard: widget selection, aggregations and caching."""

from kora.dashboard.cache import invalidate
from kora.dashboard.service import DashboardView, WidgetView, dashboard_view, widget_payload
from kora.dashboard.widgets import DEFAULT_RANGE, RANGES

__all__ = [
    "DEFAULT_RANGE",
    "RANGES",
    "DashboardView",
    "WidgetView",
    "dashboard_view",
    "invalidate",
    "widget_payload",
]
