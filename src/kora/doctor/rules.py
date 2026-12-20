"""The checks of Kora Doctor. Each returns findings with a change to copy.

Static rules read the admin's configuration and the models' indexes; the
``probed_*`` rules read the measurements of :mod:`kora.doctor.probe`. Codes are
stable and documented (docs/doctor.md):

* KD101 filter on a column without an index; KD102 ordering on one;
* KD201 ``icontains`` search on a large table;
* KD301 a column that queries for every row (N+1); KD302 ``__str__`` that queries;
* KD401 no ``search_fields`` (absent from the search and the command palette);
* KD501 a relation filter listing every row of a large table.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Final

from django.core.exceptions import FieldDoesNotExist
from django.utils.formats import number_format
from django.utils.text import capfirst
from django.utils.translation import gettext

from kora.doctor.findings import Finding, Severity
from kora.doctor.indexes import is_indexed, resolve
from kora.doctor.probe import relation_paths
from kora.introspection.heuristics import searchable_fields

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

    from django.contrib.admin import ModelAdmin
    from django.db.models import Model

    from kora.conf import KoraSettings
    from kora.doctor.probe import Cost, Probe

SMALL_TABLE: Final = 1_000
"""Below this many rows, a missing index costs nothing worth reporting."""
LARGE_TABLE: Final = 10_000
HEAVY_COLUMN: Final = 3
"""Queries per row from which an N+1 column is critical."""
SEARCH_PREFIXES: Final = ("^", "=", "@")


@dataclass(frozen=True)
class Subject:
    """An admin under examination, with what the rules need to know about it."""

    model: type[Model]
    model_admin: ModelAdmin[Any]
    rows: int
    vendor: str
    settings: KoraSettings
    count_rows: Callable[[type[Model]], int]
    """Row count (estimated when possible) of another model."""


# --- Snippets -------------------------------------------------------------------------


def _model_file(model: type[Model]) -> str:
    return model.__module__.replace(".", "/") + ".py"


def _meta_snippet(model: type[Model], line: str) -> str:
    return (
        f"# {_model_file(model)}\n"
        f"class {model.__name__}(models.Model):\n"
        "    ...\n\n"
        "    class Meta:\n"
        f"        indexes = [{line}]"
    )


def _admin_name(model_admin: ModelAdmin[Any]) -> str:
    original = getattr(type(model_admin), "kora_original_class", type(model_admin))
    return original.__name__


def _admin_snippet(model_admin: ModelAdmin[Any], *lines: str) -> str:
    body = "\n".join(f"    {line}" if line else "" for line in lines)
    return f"class {_admin_name(model_admin)}(admin.ModelAdmin):\n{body}"


def _python_list(values: Iterable[str]) -> str:
    return "[" + ", ".join(f'"{value}"' for value in values) + "]"


def _number(value: int) -> str:
    return number_format(value, force_grouping=True)


def _size_severity(rows: int, settings: KoraSettings) -> Severity | None:
    if rows < SMALL_TABLE:
        return None
    if rows >= settings.estimated_count_threshold:
        return Severity.CRITICAL
    return Severity.WARNING if rows >= LARGE_TABLE else Severity.INFO


# --- KD101 / KD102: indexes ------------------------------------------------------------


def _filter_paths(model_admin: ModelAdmin[Any]) -> list[str]:
    paths = []
    for entry in model_admin.list_filter:
        if isinstance(entry, str):
            paths.append(entry)
        elif isinstance(entry, (list, tuple)) and entry and isinstance(entry[0], str):
            paths.append(entry[0])
    if isinstance(model_admin.date_hierarchy, str):
        paths.append(model_admin.date_hierarchy)
    return paths


def _unindexed_finding(subject: Subject, path: str, *, code: str, title: str) -> Finding | None:
    severity = _size_severity(subject.rows, subject.settings)
    resolved = resolve(subject.model, path)
    if severity is None or resolved is None or is_indexed(subject.model, path):
        return None
    target, field = resolved
    if field.get_internal_type() == "BooleanField":
        return None  # two values: an index rarely helps
    detail = gettext(
        "%(model)s has about %(rows)s rows and %(column)s has no index: the database "
        "reads the whole table for every page."
    ) % {
        "model": capfirst(target._meta.verbose_name),
        "rows": _number(subject.rows),
        "column": field.name,
    }
    fix = _meta_snippet(target, f'models.Index(fields=["{field.name}"])')
    return Finding(code, severity, title % {"field": path}, detail, fix)


def unindexed_filters(subject: Subject) -> list[Finding]:
    """KD101: ``list_filter`` / ``date_hierarchy`` on a column without an index."""
    title = gettext("Filter on %(field)s has no index")
    paths = _filter_paths(subject.model_admin)
    found = (_unindexed_finding(subject, p, code="KD101", title=title) for p in paths)
    return [finding for finding in found if finding is not None]


def _ordering_paths(subject: Subject) -> list[str]:
    ordering = subject.model_admin.ordering or subject.model._meta.ordering or ()
    return [o.lstrip("-") for o in ordering if isinstance(o, str) and o not in {"?", "pk", "-pk"}]


def unindexed_ordering(subject: Subject) -> list[Finding]:
    """KD102: default ordering on a column without an index."""
    title = gettext("Ordering by %(field)s has no index")
    paths = _ordering_paths(subject)
    found = (_unindexed_finding(subject, p, code="KD102", title=title) for p in paths)
    return [finding for finding in found if finding is not None]


# --- KD201: substring search on a large table ------------------------------------------


def _trigram_name(model: type[Model], field: str) -> str:
    return f"{(model._meta.model_name or '')[:10]}_{field[:12]}_trgm"


def substring_search(subject: Subject) -> list[Finding]:
    """KD201: ``search_fields`` without a prefix scan large tables with ``icontains``."""
    if subject.rows < subject.settings.estimated_count_threshold:
        return []
    plain = [
        name
        for name in subject.model_admin.search_fields
        if not name.startswith(SEARCH_PREFIXES) and resolve(subject.model, name) is not None
    ]
    if not plain:
        return []
    detail = gettext(
        "Searching %(fields)s uses a case-insensitive substring match: on about %(rows)s "
        "rows no ordinary index can serve it."
    ) % {"fields": ", ".join(plain), "rows": _number(subject.rows)}
    own = [name for name in plain if "__" not in name]
    if subject.vendor == "postgresql" and own:
        indexes = ", ".join(
            f'GinIndex(name="{_trigram_name(subject.model, name)}", fields=["{name}"], '
            'opclasses=["gin_trgm_ops"])'
            for name in own
        )
        fix = (
            "# Needs django.contrib.postgres and the pg_trgm extension\n"
            "# (TrigramExtension() in a migration).\n"
            "from django.contrib.postgres.indexes import GinIndex\n\n"
            + _meta_snippet(subject.model, indexes)
        )
    else:
        prefixed = [f"^{name}" for name in plain]
        fix = _admin_snippet(
            subject.model_admin,
            "# ^ matches the start of the text and can use an ordinary index.",
            f"search_fields = {_python_list(prefixed)}",
        )
    title = gettext("Search scans the whole table")
    return [Finding("KD201", Severity.WARNING, title, detail, fix)]


# --- KD401: not searchable -------------------------------------------------------------


def not_searchable(subject: Subject) -> list[Finding]:
    """KD401: no ``search_fields``: absent from the global search and the palette."""
    if subject.model_admin.search_fields:
        return []
    candidates = list(searchable_fields(subject.model._meta.concrete_fields)[:3]) or ["=id"]
    detail = gettext(
        "%(model)s has no search_fields: its objects cannot be found from the search "
        "box nor the command palette (Ctrl+K)."
    ) % {"model": capfirst(subject.model._meta.verbose_name)}
    fix = _admin_snippet(subject.model_admin, f"search_fields = {_python_list(candidates)}")
    severity = Severity.WARNING if subject.rows >= SMALL_TABLE else Severity.INFO
    return [Finding("KD401", severity, gettext("Not searchable"), detail, fix)]


# --- KD501: relation filter over a large table -----------------------------------------


def _default_relation_filters(model_admin: ModelAdmin[Any]) -> list[str]:
    """``list_filter`` entries given as a bare name: Django picks the default filter."""
    return [entry for entry in model_admin.list_filter if isinstance(entry, str)]


def large_relation_filters(subject: Subject) -> list[Finding]:
    """KD501: a relation filter lists every row of a large related table."""
    findings = []
    for path in _default_relation_filters(subject.model_admin):
        related = _related_model(subject.model, path)
        if related is None:
            continue
        rows = subject.count_rows(related)
        if rows < subject.settings.fk_autocomplete_threshold:
            continue
        severity = (
            Severity.CRITICAL
            if rows >= subject.settings.estimated_count_threshold
            else Severity.WARNING
        )
        detail = gettext(
            "The %(field)s filter lists every %(model)s (about %(rows)s) in the sidebar of "
            "every page of the list."
        ) % {"field": path, "model": related._meta.verbose_name, "rows": _number(rows)}
        fix = _admin_snippet(
            subject.model_admin,
            "# Only the values actually used by this list:",
            f'list_filter = [("{path}", admin.RelatedOnlyFieldListFilter)]',
        )
        title = gettext("Filter on %(field)s loads a large table") % {"field": path}
        findings.append(Finding("KD501", severity, title, detail, fix))
    return findings


def _related_model(model: type[Model], path: str) -> type[Model] | None:
    """Model a relation path ends on (``"customer"``, ``"order__customer"``), else ``None``."""
    current = model
    for part in path.split("__"):
        try:
            field = current._meta.get_field(part)
        except FieldDoesNotExist:
            return None
        related = field.related_model
        if not field.is_relation or not isinstance(related, type):
            return None
        current = related
    return None if current is model else current


# --- KD301 / KD302: queries per row ----------------------------------------------------


def _loading_fix(subject: Subject, probe: Probe, cost: Cost) -> str:
    paths = relation_paths(subject.model, cost.models)
    lines: list[str] = []
    if forward := paths.get("select_related"):
        joined = dict.fromkeys([*probe.select_related, *forward])
        lines.append(f"list_select_related = {_python_list(joined)}")
    if prefetched := paths.get("prefetch_related"):
        if lines:
            lines.append("")
        lines += [
            "def get_queryset(self, request):",
            "    queryset = super().get_queryset(request)",
            f"    return queryset.prefetch_related({', '.join(repr(p) for p in prefetched)})",
        ]
    return _admin_snippet(subject.model_admin, *lines) if lines else ""


def _models_text(cost: Cost) -> str:
    return ", ".join(str(model._meta.verbose_name) for model in cost.models) or "?"


def probed_columns(subject: Subject, probe: Probe) -> list[Finding]:
    """KD301: a ``list_display`` column runs queries for every row."""
    findings = []
    for name, cost in probe.columns.items():
        if not cost.rows or cost.queries < cost.rows:
            continue
        severity = Severity.CRITICAL if cost.per_row >= HEAVY_COLUMN else Severity.WARNING
        detail = gettext(
            "Column %(column)s ran %(queries)s queries for %(rows)s rows (reading "
            "%(models)s): a page of 100 rows costs about %(page)s extra queries."
        ) % {
            "column": name,
            "queries": cost.queries,
            "rows": cost.rows,
            "models": _models_text(cost),
            "page": round(cost.per_row * 100),
        }
        title = gettext("Column %(column)s queries for every row") % {"column": name}
        fix = _loading_fix(subject, probe, cost)
        findings.append(Finding("KD301", severity, title, detail, fix))
    return findings


def probed_text(subject: Subject, probe: Probe) -> list[Finding]:
    """KD302: ``__str__`` runs queries."""
    cost = probe.text
    if not cost.rows or cost.queries < cost.rows:
        return []
    detail = gettext(
        "Turning a %(model)s into text runs a query (reading %(models)s). It happens on "
        "every list, foreign key widget, search result and history entry that names one."
    ) % {"model": subject.model._meta.verbose_name, "models": _models_text(cost)}
    fix = _loading_fix(subject, probe, cost)
    title = gettext("__str__ runs a query")
    return [Finding("KD302", Severity.WARNING, title, detail, fix)]


STATIC_RULES: Final[tuple[Callable[[Subject], list[Finding]], ...]] = (
    unindexed_filters,
    unindexed_ordering,
    substring_search,
    large_relation_filters,
    not_searchable,
)
PROBED_RULES: Final[tuple[Callable[[Subject, Probe], list[Finding]], ...]] = (
    probed_columns,
    probed_text,
)
