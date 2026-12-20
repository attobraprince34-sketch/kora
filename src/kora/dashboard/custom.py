"""Your own dashboard widgets.

Subclass :class:`KpiWidget`, :class:`DistributionWidget` or :class:`ListWidget`,
implement its one method and register the class, for instance in ``admin.py``::

    from kora.dashboard import KpiWidget, register


    @register
    class PendingOrders(KpiWidget):
        title = "Pending orders"
        models = ("shop.Order",)

        def get_value(self, request, period):
            return Order.objects.filter(status="pending").count()

A widget is shown to a user only if they can view every model of ``models`` and
:meth:`Widget.has_permission` returns ``True``; the widget endpoint applies the
same rule. Without ``models``, only superusers see it unless ``has_permission``
says otherwise. Values are inserted as text: labels are never read as HTML.
"""

from __future__ import annotations

import logging
import math
import re
from decimal import Decimal
from typing import TYPE_CHECKING, Any, ClassVar, Final, NamedTuple

from django.core.exceptions import ImproperlyConfigured
from django.utils.translation import gettext

from kora.dashboard.widgets import DISTRIBUTION_SIZE, WidgetKind, WidgetSpec

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence

    from django.http import HttpRequest
    from django.utils.functional import Promise

    from kora.dashboard.queries import Period

logger = logging.getLogger("kora")

Number = int | float | Decimal
Payload = dict[str, Any]

MAX_WIDGETS: Final = 12
"""Registered widgets shown at most (the first ones registered)."""
MAX_ROWS: Final = 10
MAX_SERIES_POINTS: Final = 366
MAX_LABEL: Final = 200
_KEY: Final = re.compile(r"[a-z0-9_]{1,60}")
_MODEL_LABEL: Final = re.compile(r"\w+\.\w+")
_SAFE_URL: Final = re.compile(r"(?:/(?![/\\])|https?://)\S*", re.IGNORECASE)


class Kpi(NamedTuple):
    """A KPI value, with an optional previous value (shows the change) and a trend."""

    value: Number
    previous: Number | None = None
    series: Sequence[Number] = ()


class Row(NamedTuple):
    """One row of a :class:`ListWidget`; ``url`` makes its label a link."""

    label: str
    value: Number
    url: str | None = None


def _number(value: object) -> int | float:
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        message = f"a dashboard value must be a number, not {type(value).__name__}"
        raise TypeError(message)
    result = float(value) if isinstance(value, Decimal) else value
    if isinstance(result, float) and not math.isfinite(result):
        message = "a dashboard value must be finite"
        raise ValueError(message)
    return result


def _label(value: object) -> str:
    return str(value)[:MAX_LABEL]


def safe_url(url: object) -> str | None:
    """``url`` if it is a site path or an http(s) URL; ``None`` otherwise (never a script)."""
    if url is None or url == "":
        return None
    if isinstance(url, str) and _SAFE_URL.fullmatch(url):
        return url
    logger.warning("Kora ignored the dashboard link %r: not a path nor an http(s) URL.", url)
    return None


class Widget:
    """Base class of custom widgets; subclass one of the concrete kinds instead."""

    kind: ClassVar[WidgetKind]
    key: ClassVar[str] = ""
    """Identifier in URLs and in saved layouts; default: the class name in snake case."""
    title: ClassVar[str | Promise] = ""
    models: ClassVar[Sequence[str]] = ()
    """Labels (``app_label.ModelName``) of the models the user must be allowed to view."""
    uses_range: ClassVar[bool] = True
    """Whether the data depends on the period selected on the dashboard."""
    cache_timeout: ClassVar[int | None] = None
    """Seconds the data is cached, per user; ``None``: ``KORA["dashboard_cache_ttl"]``."""

    def has_permission(self, request: HttpRequest) -> bool:
        """Whether ``request.user`` may see the widget, on top of ``models``."""
        return bool(self.models) or bool(getattr(request.user, "is_superuser", False))

    def payload(self, request: HttpRequest, period: Period) -> Payload:  # pragma: no cover
        """Return the JSON data of the widget, in the format of its kind."""
        raise NotImplementedError


class KpiWidget(Widget):
    """A big number, like the KPI cards. Implement :meth:`get_value`."""

    kind = WidgetKind.KPI

    def get_value(self, request: HttpRequest, period: Period) -> Number | Kpi:
        """Return the number to show, or a :class:`Kpi` with a previous value and a trend."""
        raise NotImplementedError

    def get_url(self, request: HttpRequest) -> str | None:
        """Where the title links to (a change list, a report...); ``None``: no link."""
        return None

    def payload(self, request: HttpRequest, period: Period) -> Payload:
        """Format :meth:`get_value` like the automatic KPI cards."""
        result = self.get_value(request, period)
        kpi = result if isinstance(result, Kpi) else Kpi(result)
        value = _number(kpi.value)
        url = safe_url(self.get_url(request))
        data: Payload = {"value": value, "approximate": False, "url": url}
        if kpi.previous is not None:
            previous = _number(kpi.previous)
            data["change"] = round((value - previous) / previous * 100, 1) if previous else None
        series = [_number(point) for point in list(kpi.series)[:MAX_SERIES_POINTS]]
        if series:
            data |= {"series": series, "current": value, "change": data.get("change")}
        return data


class DistributionWidget(Widget):
    """A ring of shares, like the automatic distributions. Implement :meth:`get_segments`."""

    kind = WidgetKind.DISTRIBUTION

    def get_segments(self, request: HttpRequest, period: Period) -> Iterable[tuple[str, Number]]:
        """``(label, value)`` pairs, largest first; beyond five, the rest is merged in "Other"."""
        raise NotImplementedError

    def payload(self, request: HttpRequest, period: Period) -> Payload:
        """Format :meth:`get_segments` like the automatic distributions."""
        segments_in = self.get_segments(request, period)
        pairs = [(_label(label), _number(value)) for label, value in segments_in]
        segments = [
            {"label": label, "value": value, "other": False}
            for label, value in pairs[:DISTRIBUTION_SIZE]
        ]
        rest = sum(value for _, value in pairs[DISTRIBUTION_SIZE:])
        if rest:
            segments.append({"label": gettext("Other"), "value": rest, "other": True})
        total = sum(value for _, value in pairs)
        return {"segments": segments, "total": total, "ranged": self.uses_range}


class ListWidget(Widget):
    """A ranked list, like the automatic top list. Implement :meth:`get_rows`."""

    kind = WidgetKind.TOP

    def get_rows(self, request: HttpRequest, period: Period) -> Iterable[Row | tuple[Any, ...]]:
        """Rows (:class:`Row` or ``(label, value[, url])``), at most ten shown."""
        raise NotImplementedError

    def payload(self, request: HttpRequest, period: Period) -> Payload:
        """Format :meth:`get_rows` like the automatic top list."""
        rows = []
        for entry in list(self.get_rows(request, period))[:MAX_ROWS]:
            row = Row(*entry)
            rows.append(
                {"label": _label(row.label), "value": _number(row.value), "url": safe_url(row.url)}
            )
        return {"rows": rows, "ranged": self.uses_range}


_KINDS: Final = (KpiWidget, DistributionWidget, ListWidget)
_registry: dict[str, type[Widget]] = {}


def _key(widget: type[Widget]) -> str:
    return widget.key or re.sub(r"(?<!^)(?=[A-Z])", "_", widget.__name__).lower()


def _check(widget: type[Widget], key: str) -> None:
    if not isinstance(widget, type) or not issubclass(widget, _KINDS):
        message = "Kora widgets must subclass KpiWidget, DistributionWidget or ListWidget."
        raise ImproperlyConfigured(message)
    if not _KEY.fullmatch(key):
        message = f"Widget key {key!r} must be 1 to 60 lower-case letters, digits or _."
        raise ImproperlyConfigured(message)
    if not str(widget.title):
        message = f"Widget {widget.__name__} needs a title."
        raise ImproperlyConfigured(message)
    if isinstance(widget.models, str) or not all(
        isinstance(label, str) and _MODEL_LABEL.fullmatch(label) for label in widget.models
    ):
        message = f"{widget.__name__}.models must be a sequence of 'app_label.ModelName'."
        raise ImproperlyConfigured(message)
    if _registry.get(key, widget) is not widget:
        message = f"Another dashboard widget is already registered as {key!r}."
        raise ImproperlyConfigured(message)


def register(widget: type[Widget]) -> type[Widget]:
    """Add ``widget`` to the dashboard (usable as a class decorator)."""
    key = _key(widget) if isinstance(widget, type) and issubclass(widget, Widget) else ""
    _check(widget, key)
    _registry[key] = widget
    return widget


def unregister(widget: type[Widget]) -> None:
    """Remove ``widget`` from the dashboard (no error if it is not registered)."""
    key = _key(widget)
    if _registry.get(key) is widget:
        del _registry[key]


def registered() -> dict[str, type[Widget]]:
    """Return the registered widgets by key, in registration order."""
    return dict(_registry)


def allowed_specs(request: HttpRequest, visible: set[str]) -> tuple[WidgetSpec, ...]:
    """Specs of the registered widgets ``request.user`` may see (``visible``: model labels)."""
    specs = []
    for key, widget in list(_registry.items())[:MAX_WIDGETS]:
        if not set(widget.models) <= visible:
            continue
        try:
            allowed = widget().has_permission(request)
        except Exception:
            logger.exception("Kora could not check the permission of widget %s.", key)
            allowed = False
        if allowed:
            specs.append(
                WidgetSpec(
                    widget.kind,
                    str(widget.title),
                    tuple(widget.models),
                    key=key,
                    ranged=widget.uses_range,
                )
            )
    return tuple(specs)
