"""The dashboard of one request: which widgets, and the data of one widget."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING, Any

from django.http import Http404
from django.urls import NoReverseMatch, reverse
from django.utils.translation import gettext

from kora.dashboard import custom, payloads
from kora.dashboard.builders import Candidate, build_layout
from kora.dashboard.cache import cached, scope
from kora.dashboard.payloads import admin_profile
from kora.dashboard.queries import Period, today
from kora.dashboard.widgets import DEFAULT_RANGE, RANGES, WidgetKind
from kora.permissions import visible_model_admins

if TYPE_CHECKING:
    from django.contrib.admin import AdminSite, ModelAdmin
    from django.db.models import Model
    from django.http import HttpRequest

    from kora.conf import KoraSettings
    from kora.dashboard.widgets import DashboardLayout, WidgetSpec


def _candidate(model: type[Model], model_admin: ModelAdmin[Any]) -> Candidate | None:
    admin_class = type(model_admin)
    if getattr(admin_class, "kora_enabled", True) is False:
        return None
    forced = getattr(admin_class, "kora_dashboard", None)
    profile = admin_profile(model, model_admin)
    sums = getattr(admin_class, "kora_kpi_sum", ())
    valid_sums = sums if isinstance(sums, (list, tuple)) else ()
    return Candidate(
        profile=profile,
        forced=forced if isinstance(forced, bool) else None,
        kpi_sums=tuple(name for name in valid_sums if name in profile.numeric_fields),
    )


@dataclass(frozen=True)
class DashboardRequest:
    """A request, its admin site and the models its user can view."""

    request: HttpRequest
    site: AdminSite
    settings: KoraSettings
    admins: dict[type[Model], ModelAdmin[Any]] = field(default_factory=dict)

    @classmethod
    def build(
        cls, request: HttpRequest, site: AdminSite, settings: KoraSettings
    ) -> DashboardRequest:
        """Collect the models ``request.user`` can view (the only ones ever queried)."""
        return cls(request, site, settings, visible_model_admins(request, site))

    def lookup(self, label: str) -> tuple[type[Model], ModelAdmin[Any]]:
        """Return the visible model labelled ``label`` and its admin; ``Http404`` otherwise."""
        for model, model_admin in self.admins.items():
            if model._meta.label == label:
                return model, model_admin
        raise Http404

    def admin_url(self, model: type[Model], view: str, *args: object) -> str | None:
        """URL of an admin view of ``model`` on this site, if it resolves."""
        name = f"{self.site.name}:{model._meta.app_label}_{model._meta.model_name}_{view}"
        try:
            return reverse(name, args=args, current_app=self.site.name)
        except NoReverseMatch:
            return None

    def layout(self) -> DashboardLayout:
        """Choose the widgets this user may see."""
        candidates = [c for m, a in self.admins.items() if (c := _candidate(m, a)) is not None]
        visible = {model._meta.label for model in self.admins}
        layout = build_layout(candidates, visible)
        return replace(layout, custom=custom.allowed_specs(self.request, visible))


@dataclass(frozen=True)
class WidgetView:
    """A widget as the index template renders it (a skeleton, filled by JS)."""

    spec: WidgetSpec
    url: str

    @property
    def id(self) -> str:
        """The widget id (the key of saved dashboard layouts)."""
        return self.spec.id

    @property
    def kind(self) -> str:
        """The widget kind, as a string."""
        return self.spec.kind.value

    @property
    def title(self) -> str:
        """The widget title."""
        return self.spec.title

    @property
    def dom_id(self) -> str:
        """An HTML id derived from the widget id."""
        return "kora-widget-" + self.spec.id.replace(".", "-")

    @property
    def uses_range(self) -> bool:
        """Whether the period selector applies to this widget."""
        return self.spec.uses_range


@dataclass(frozen=True)
class DashboardView:
    """The index page's dashboard: widgets grouped by row, and the periods."""

    kpis: tuple[WidgetView, ...]
    timeseries: WidgetView | None
    distributions: tuple[WidgetView, ...]
    top_lists: tuple[WidgetView, ...]
    activity: WidgetView | None
    cards: tuple[WidgetView, ...] = ()
    ranges: tuple[int, ...] = RANGES
    default_range: int = DEFAULT_RANGE

    @property
    def strings(self) -> dict[str, str]:
        """Translated strings used by ``dashboard.js`` (passed with ``json_script``)."""
        return {
            "estimated": gettext("Estimated"),
            "vsPrevious": gettext("vs. the previous period"),
            "trend": gettext("Trend over the period"),
            "date": gettext("Date"),
            "showTable": gettext("Show as a table"),
            "hideTable": gettext("Hide the table"),
            "empty": gettext("No data for this period."),
            "noActivity": gettext("No recent activity."),
            "error": gettext("This widget could not be loaded."),
            "retry": gettext("Retry"),
            "addition": gettext("Added"),
            "change": gettext("Changed"),
            "deletion": gettext("Deleted"),
            "customize": gettext("Customize"),
            "done": gettext("Done"),
            "reset": gettext("Reset"),
            "help": gettext(
                "Drag the widgets to reorder them, or use the arrow keys on their handle."
            ),
            "hiddenTitle": gettext("Hidden widgets"),
            "noneHidden": gettext("No hidden widget."),
            "move": gettext("Move %(title)s"),
            "hide": gettext("Hide %(title)s"),
            "show": gettext("Show %(title)s"),
            "moved": gettext("%(title)s moved to position %(position)s of %(total)s."),
            "hidden": gettext("%(title)s hidden."),
            "shown": gettext("%(title)s shown."),
            "restored": gettext("Default layout restored."),
            "unsaved": gettext("The layout could not be saved in this browser."),
        }


def dashboard_view(
    request: HttpRequest, site: AdminSite, settings: KoraSettings
) -> DashboardView | None:
    """Build the index page's dashboard, or ``None`` (stock index) if there is none."""
    context = DashboardRequest.build(request, site, settings)
    if not settings.dashboard or not context.admins:
        return None
    layout = context.layout()

    def view(spec: WidgetSpec) -> WidgetView:
        url = reverse(f"{site.name}:kora_widget", args=[spec.id], current_app=site.name)
        return WidgetView(spec, url)

    return DashboardView(
        kpis=tuple(view(s) for s in (*layout.kpis, *layout.custom_kpis)),
        timeseries=view(layout.timeseries) if layout.timeseries else None,
        distributions=tuple(view(s) for s in layout.distributions),
        top_lists=tuple(view(s) for s in layout.top_lists),
        activity=view(layout.activity) if layout.activity else None,
        cards=tuple(view(s) for s in layout.custom_cards),
    )


def scope_of(request: HttpRequest) -> str:
    """Cache scope of custom widgets: always the user (their data may depend on it)."""
    return f"user:{request.user.pk}"


def _custom_payload(
    context: DashboardRequest, spec: WidgetSpec, period: Period
) -> dict[str, object]:
    widget = custom.registered()[spec.key]()
    ttl = widget.cache_timeout
    return cached(
        (spec.id, period.days if spec.ranged else 0, period.end, scope_of(context.request)),
        context.settings.dashboard_cache_ttl if ttl is None else ttl,
        lambda: widget.payload(context.request, period),
    )


def widget_payload(
    request: HttpRequest, site: AdminSite, settings: KoraSettings, widget_id: str, days: int
) -> dict[str, object]:
    """Return the data of widget ``widget_id``; ``Http404`` unless the user has it."""
    context = DashboardRequest.build(request, site, settings)
    if not settings.dashboard or not context.admins:  # same rule as dashboard_view
        raise Http404
    spec = context.layout().find(widget_id)
    if spec is None:
        raise Http404
    period = Period(days, today())
    if spec.key:
        data = _custom_payload(context, spec, period)
    elif spec.kind is WidgetKind.ACTIVITY:
        data = payloads.activity(context)
    else:
        admins = [context.lookup(label)[1] for label in spec.models]
        data = cached(
            (spec.id, days, period.end, scope(request, admins)),
            settings.dashboard_cache_ttl,
            lambda: payloads.compute(context, spec, period),
        )
    return {
        "id": spec.id,
        "kind": spec.kind.value,
        "title": spec.title,
        "range": days,
        "data": data,
    }
