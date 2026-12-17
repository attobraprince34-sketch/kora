"""Choose the dashboard widgets from model profiles. Pure: no request, no query.

Selection rules (``docs/plan.md`` Q9):

* a model whose admin sets ``kora_dashboard = False`` is never shown;
* models with ``kora_dashboard = True`` come first, then the project's models,
  then ``django.contrib`` ones, each group in ``app_label.model`` order;
* KPI cards (at most :data:`~kora.dashboard.widgets.MAX_KPIS`): one row count per
  model that has a reference date (or is forced), followed by one card per field
  of its ``kora_kpi_sum``;
* the main curve plots the KPI models that have a reference date;
* donuts: the first choices field, else the first boolean, of the first models;
* top list: the first foreign key pointing to a model the user can view.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from django.apps import apps
from django.utils.text import capfirst
from django.utils.translation import gettext

from kora.dashboard.widgets import (
    MAX_DISTRIBUTIONS,
    MAX_KPIS,
    MAX_SERIES,
    MAX_TOP_LISTS,
    DashboardLayout,
    WidgetKind,
    WidgetSpec,
)

if TYPE_CHECKING:
    from collections.abc import Collection, Iterable, Sequence

    from kora.introspection import ModelProfile


@dataclass(frozen=True)
class Candidate:
    """A model the user can view, with its admin's dashboard options."""

    profile: ModelProfile
    forced: bool | None = None
    """``kora_dashboard``: ``True`` forces inclusion, ``False`` excludes."""
    kpi_sums: tuple[str, ...] = ()
    """Numeric fields of ``kora_kpi_sum`` (already validated)."""

    @property
    def label(self) -> str:
        """``app_label.ModelName``."""
        return self.profile.label

    @property
    def plural(self) -> str:
        """Capitalised plural verbose name."""
        return str(capfirst(self.profile.model._meta.verbose_name_plural))

    def field_name(self, name: str) -> str:
        """Verbose name of the field ``name``."""
        field = self.profile.model._meta.get_field(name)
        return str(getattr(field, "verbose_name", name))


def _rank(candidate: Candidate) -> tuple[bool, bool]:
    is_contrib = candidate.profile.model.__module__.startswith("django.contrib.")
    return (candidate.forced is not True, is_contrib)


def ordered_candidates(candidates: Iterable[Candidate]) -> list[Candidate]:
    """Drop excluded models; forced first, ``django.contrib`` last (stable order)."""
    return sorted((c for c in candidates if c.forced is not False), key=_rank)


def kpi_widgets(candidates: Sequence[Candidate]) -> tuple[WidgetSpec, ...]:
    """Row count cards, each followed by its ``kora_kpi_sum`` cards."""
    cards: list[WidgetSpec] = []
    for candidate in candidates:
        if candidate.profile.date_field is None and candidate.forced is not True:
            continue
        cards.append(WidgetSpec(WidgetKind.KPI, candidate.plural, (candidate.label,)))
        cards += [
            WidgetSpec(
                WidgetKind.KPI,
                gettext("%(field)s (%(model)s)")
                % {"field": capfirst(candidate.field_name(name)), "model": candidate.plural},
                (candidate.label,),
                name,
            )
            for name in candidate.kpi_sums
        ]
    return tuple(cards[:MAX_KPIS])


def timeseries_widget(
    candidates: Sequence[Candidate], kpis: Sequence[WidgetSpec]
) -> WidgetSpec | None:
    """Plot new rows per day of the KPI models that have a date (the main curve)."""
    dated = {c.label for c in candidates if c.profile.date_field is not None}
    labels = list(dict.fromkeys(w.models[0] for w in kpis if w.models[0] in dated))
    if not labels:
        return None
    return WidgetSpec(WidgetKind.TIMESERIES, gettext("Activity"), tuple(labels[:MAX_SERIES]))


def distribution_widgets(candidates: Sequence[Candidate]) -> tuple[WidgetSpec, ...]:
    """Donuts: one per model, on its first choices field, else its first boolean."""
    donuts: list[WidgetSpec] = []
    for candidate in candidates:
        fields = candidate.profile.choice_fields or candidate.profile.boolean_fields
        if not fields:
            continue
        title = gettext("%(model)s by %(field)s") % {
            "model": candidate.plural,
            "field": candidate.field_name(fields[0]),
        }
        donuts.append(WidgetSpec(WidgetKind.DISTRIBUTION, title, (candidate.label,), fields[0]))
    return tuple(donuts[:MAX_DISTRIBUTIONS])


def top_widgets(
    candidates: Sequence[Candidate], visible: Collection[str]
) -> tuple[WidgetSpec, ...]:
    """Top lists: rows grouped by a foreign key to a model the user can view."""
    lists: list[WidgetSpec] = []
    for candidate in candidates:
        key = next(
            (fk for fk in candidate.profile.foreign_keys if fk.related_label in visible), None
        )
        if key is None:
            continue
        related = apps.get_model(key.related_label)
        title = gettext("Top %(related)s by %(model)s") % {
            "related": related._meta.verbose_name_plural,
            "model": candidate.profile.model._meta.verbose_name_plural,
        }
        lists.append(WidgetSpec(WidgetKind.TOP, title, (candidate.label,), key.name))
    return tuple(lists[:MAX_TOP_LISTS])


def build_layout(candidates: Iterable[Candidate], visible: Collection[str]) -> DashboardLayout:
    """Lay out the dashboard of a user who can view the models of ``candidates``.

    ``visible`` holds the labels of every model the user can view, including the
    ones excluded from the dashboard (a top list may still point to them).
    """
    ordered = ordered_candidates(candidates)
    kpis = kpi_widgets(ordered)
    return DashboardLayout(
        kpis=kpis,
        timeseries=timeseries_widget(ordered, kpis),
        distributions=distribution_widgets(ordered),
        top_lists=top_widgets(ordered, visible),
        activity=WidgetSpec(WidgetKind.ACTIVITY, gettext("Recent activity")),
    )
