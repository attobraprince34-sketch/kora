"""JSON-ready data of each widget kind. Queries run on the admins' querysets only."""

from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING, Any

from django.contrib.admin.utils import quote
from django.db.models import BooleanField, Field, ForeignKey
from django.utils.text import capfirst
from django.utils.translation import gettext

from kora import compat
from kora.dashboard import queries
from kora.dashboard.widgets import ACTIVITY_SIZE, DISTRIBUTION_SIZE, TOP_SIZE, WidgetKind
from kora.db import estimate_rows
from kora.introspection import get_profile

if TYPE_CHECKING:
    from django.contrib.admin import ModelAdmin
    from django.contrib.admin.models import LogEntry
    from django.db.models import Model, QuerySet

    from kora.dashboard.queries import Number, Period
    from kora.dashboard.service import DashboardRequest
    from kora.dashboard.widgets import WidgetSpec
    from kora.introspection import ModelProfile

Payload = dict[str, Any]


def admin_profile(model: type[Model], model_admin: ModelAdmin[Any]) -> ModelProfile:
    """Return the profile of ``model``, honouring the admin's ``kora_date_field``."""
    date_field = getattr(type(model_admin), "kora_date_field", None)
    return get_profile(model, date_field if isinstance(date_field, str) else None)


def number(value: Number) -> int | float:
    """Convert to a JSON number (decimals become floats: the dashboard only displays them)."""
    return float(value) if isinstance(value, Decimal) else value


def change_percent(current: Number, previous: Number) -> float | None:
    """Variation from ``previous`` to ``current``, in percent (``None`` from zero)."""
    if not previous:
        return None
    return round((float(current) - float(previous)) / float(previous) * 100, 1)


def _kpi_total(
    context: DashboardRequest, model: type[Model], queryset: QuerySet[Any], sum_field: str
) -> tuple[Number, bool]:
    """Return the card's big number, and whether it is an estimate (large tables)."""
    if not sum_field and compat.queryset_is_unfiltered(queryset):
        estimate = estimate_rows(model, queryset.db)
        if estimate is not None and estimate >= context.settings.estimated_count_threshold:
            return estimate, True
    return queries.total(queryset, sum_field), False


def kpi(context: DashboardRequest, spec: WidgetSpec, period: Period) -> Payload:
    """Total, variation over the period and a daily sparkline."""
    model, model_admin = context.lookup(spec.models[0])
    queryset = model_admin.get_queryset(context.request)
    value, approximate = _kpi_total(context, model, queryset, spec.field)
    payload: Payload = {
        "value": number(value),
        "approximate": approximate,
        "url": context.admin_url(model, "changelist"),
    }
    date_field = admin_profile(model, model_admin).date_field
    if date_field is None:
        return payload
    values = queries.daily_values(
        queryset, date_field, period.previous_start, period.end, spec.field
    )
    previous_days = [day for day in values if day < period.start]
    current = sum((values[day] for day in values if day >= period.start), start=0)
    previous = sum((values[day] for day in previous_days), start=0)
    return payload | {
        "dates": [day.isoformat() for day in period.dates()],
        "series": [number(v) for v in queries.fill_days(values, period.dates())],
        "current": number(current),
        "previous": number(previous),
        "change": change_percent(current, previous),
    }


def timeseries(context: DashboardRequest, spec: WidgetSpec, period: Period) -> Payload:
    """Count new rows per day, one series per model."""
    series = []
    for label in spec.models:
        model, model_admin = context.lookup(label)
        date_field = admin_profile(model, model_admin).date_field
        if date_field is None:
            continue
        values = queries.daily_values(
            model_admin.get_queryset(context.request), date_field, period.start, period.end
        )
        series.append(
            {
                "label": str(capfirst(model._meta.verbose_name_plural)),
                "values": [number(v) for v in queries.fill_days(values, period.dates())],
            }
        )
    return {"dates": [day.isoformat() for day in period.dates()], "series": series}


def _in_period(
    queryset: QuerySet[Any], profile: ModelProfile, period: Period
) -> tuple[QuerySet[Any], bool]:
    """Rows of the period when the model has a reference date, else every row."""
    if profile.date_field is None:
        return queryset, False
    return queries.in_days(queryset, profile.date_field, period.start, period.end), True


def _value_label(model: type[Model], field_name: str, value: object) -> str:
    field = model._meta.get_field(field_name)
    if isinstance(field, BooleanField) or isinstance(value, bool) or value is None:
        labels = {True: gettext("Yes"), False: gettext("No"), None: gettext("Unknown")}
        return labels[value if isinstance(value, bool) else None]
    choices = dict(field.flatchoices) if isinstance(field, Field) else {}
    return str(choices.get(value, value))


def distribution(context: DashboardRequest, spec: WidgetSpec, period: Period) -> Payload:
    """Rows per value of a choices or boolean field; small groups merged in "Other"."""
    model, model_admin = context.lookup(spec.models[0])
    profile = admin_profile(model, model_admin)
    queryset, ranged = _in_period(model_admin.get_queryset(context.request), profile, period)
    groups = queries.group_counts(queryset, spec.field)
    segments = [
        {"label": _value_label(model, spec.field, value), "value": count, "other": False}
        for value, count in groups[:DISTRIBUTION_SIZE]
    ]
    rest = sum(count for _, count in groups[DISTRIBUTION_SIZE:])
    if rest:
        segments.append({"label": gettext("Other"), "value": rest, "other": True})
    return {"segments": segments, "total": sum(c for _, c in groups), "ranged": ranged}


def top(context: DashboardRequest, spec: WidgetSpec, period: Period) -> Payload:
    """List the related objects with the most rows, skipping hidden ones."""
    model, model_admin = context.lookup(spec.models[0])
    profile = admin_profile(model, model_admin)
    queryset, ranged = _in_period(model_admin.get_queryset(context.request), profile, period)
    key = model._meta.get_field(spec.field)
    info = next(fk for fk in profile.foreign_keys if fk.name == spec.field)
    related_model, related_admin = context.lookup(info.related_label)
    if not isinstance(key, ForeignKey):  # pragma: no cover - profiles only list foreign keys
        raise TypeError(spec.field)
    target = key.target_field.attname
    counts = queries.top_values(queryset, spec.field, TOP_SIZE * 2)
    visible = related_admin.get_queryset(context.request).in_bulk(
        [value for value, _ in counts], field_name=target
    )
    rows = [
        {
            "label": str(visible[value]),
            "value": count,
            "url": context.admin_url(related_model, "change", quote(visible[value].pk)),
        }
        for value, count in counts
        if value in visible
    ]
    return {"rows": rows[:TOP_SIZE], "ranged": ranged}


_ACTIONS = {1: "addition", 2: "change", 3: "deletion"}


def activity(context: DashboardRequest) -> Payload:
    """Latest admin actions on visible models: everyone's with ``admin.view_logentry``."""
    from django.contrib.admin.models import LogEntry  # noqa: PLC0415 - needs the admin app installed
    from django.contrib.contenttypes.models import ContentType  # noqa: PLC0415 - same

    request = context.request
    content_types = ContentType.objects.get_for_models(*context.admins, for_concrete_models=False)
    models_by_type = {ct.pk: model for model, ct in content_types.items()}
    entries = LogEntry.objects.filter(content_type__in=list(models_by_type)).select_related("user")
    if not request.user.has_perm("admin.view_logentry"):
        user_pk = request.user.pk
        entries = entries.filter(user__pk=user_pk) if user_pk is not None else entries.none()
    return {
        "entries": [
            _entry(context, entry, models_by_type[entry.content_type_id or 0])
            for entry in entries.order_by("-action_time", "-pk")[:ACTIVITY_SIZE]
        ]
    }


def _entry(context: DashboardRequest, entry: LogEntry, model: type[Model]) -> Payload:
    action = _ACTIONS.get(entry.action_flag, "change")
    url = None
    if action != "deletion" and entry.object_id:
        url = context.admin_url(model, "change", quote(entry.object_id))
    return {
        "action": action,
        "object": entry.object_repr,
        "model": str(capfirst(model._meta.verbose_name)),
        "user": entry.user.get_username(),
        "time": entry.action_time.isoformat(),
        "message": entry.get_change_message(),
        "url": url,
    }


_BUILDERS = {
    WidgetKind.KPI: kpi,
    WidgetKind.TIMESERIES: timeseries,
    WidgetKind.DISTRIBUTION: distribution,
    WidgetKind.TOP: top,
}


def compute(context: DashboardRequest, spec: WidgetSpec, period: Period) -> Payload:
    """Compute the data of a period-dependent widget (every kind but activity)."""
    return _BUILDERS[spec.kind](context, spec, period)
