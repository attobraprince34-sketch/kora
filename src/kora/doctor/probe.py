"""Read a few rows of a change list and count the queries each column costs.

Columns that read a relation for every row (N+1) and ``__str__`` methods that do
are only visible at run time. The probe builds the real change list (with Kora's
joins), renders every column of ``SAMPLE_ROWS`` objects and records the queries
run, inside a transaction that is always rolled back: a column with side effects
cannot change anything.
"""

from __future__ import annotations

import logging
import re
from collections import defaultdict
from dataclasses import dataclass
from functools import partial
from typing import TYPE_CHECKING, Any, Final

from django.apps import apps
from django.contrib.admin.utils import lookup_field
from django.db import connections, router, transaction

if TYPE_CHECKING:
    from collections.abc import Callable

    from django.contrib.admin import ModelAdmin
    from django.db.models import Model
    from django.http import HttpRequest

logger = logging.getLogger("kora")

SAMPLE_ROWS: Final = 5
SKIPPED_COLUMNS: Final = frozenset({"action_checkbox"})
_TABLE: Final = re.compile(r"""\bFROM\s+[`"\[]?(\w+)""", re.IGNORECASE)


@dataclass(frozen=True)
class Cost:
    """Queries run by one column (or ``__str__``) over the sampled rows."""

    queries: int
    rows: int
    models: tuple[type[Model], ...]
    """Models whose tables those queries read, in first-seen order."""

    @property
    def per_row(self) -> float:
        """Average number of queries per row."""
        return self.queries / self.rows if self.rows else 0.0


@dataclass(frozen=True)
class Probe:
    """Costs of the columns of a change list, and of ``__str__``."""

    columns: dict[str, Cost]
    text: Cost
    select_related: tuple[str, ...]
    """Relations the change list already joins."""


class _Recorder:
    """``execute_wrapper`` hook keeping the SQL of every query run."""

    def __init__(self) -> None:
        self.statements: list[str] = []

    def __call__(
        self,
        execute: Callable[[str, Any, bool, dict[str, Any]], Any],
        sql: str,
        params: Any,  # noqa: ANN401 - Django's execute_wrapper signature
        many: bool,  # noqa: FBT001 - Django calls the wrapper positionally
        context: dict[str, Any],
    ) -> Any:  # noqa: ANN401 - whatever the cursor returns
        self.statements.append(sql)
        return execute(sql, params, many, context)


def _models_by_table() -> dict[str, type[Model]]:
    return {model._meta.db_table.lower(): model for model in apps.get_models()}


def _measure(alias: str, rows: list[Model], render: Callable[[Model], object]) -> Cost:
    tables = _models_by_table()
    queries = 0
    seen: dict[type[Model], None] = {}
    for obj in rows:
        recorder = _Recorder()
        with connections[alias].execute_wrapper(recorder):
            try:
                render(obj)
            except Exception:  # a broken column is the project's to fix, not Kora's
                logger.debug("Kora Doctor: rendering failed for %r.", obj, exc_info=True)
        queries += len(recorder.statements)
        for sql in recorder.statements:
            for table in _TABLE.findall(sql):
                if (model := tables.get(table.lower())) is not None:
                    seen[model] = None
    return Cost(queries, len(rows), tuple(seen))


def _cell(name: str, obj: Model, *, model_admin: ModelAdmin[Any]) -> str:
    """Render one cell as the change list does: the value, then its text."""
    return str(lookup_field(name, obj, model_admin)[2])


def _joined(value: object) -> tuple[str, ...]:
    return tuple(str(v) for v in value) if isinstance(value, (list, tuple)) else ()


def probe(model_admin: ModelAdmin[Any], request: HttpRequest) -> Probe:
    """Measure the change list of ``model_admin`` as ``request.user`` sees it."""
    model = model_admin.model
    alias = router.db_for_read(model)
    with transaction.atomic(using=alias):
        changelist = model_admin.get_changelist_instance(request)
        rows = list(changelist.queryset[:SAMPLE_ROWS])
        columns = {
            name: _measure(alias, rows, partial(_cell, name, model_admin=model_admin))
            for name in changelist.list_display
            if isinstance(name, str) and name not in SKIPPED_COLUMNS and name != "__str__"
        }
        text = _measure(alias, rows, str)
        joined = _joined(model_admin.get_list_select_related(request))
        transaction.set_rollback(True, using=alias)
    return Probe(columns, text, joined)


def relation_paths(model: type[Model], targets: tuple[type[Model], ...]) -> dict[str, list[str]]:
    """How to load ``targets`` with ``model``: ``select_related`` / ``prefetch_related`` paths.

    Forward foreign keys and one-to-ones (up to three hops) are joined; reverse keys
    and many-to-many relations of ``model`` itself are prefetched. A target reachable
    neither way is left out.
    """
    paths: dict[str, list[str]] = defaultdict(list)
    for target in targets:
        if target is model:
            continue
        if (path := _forward_path(model, target)) is not None:
            paths["select_related"].append(path)
        elif (accessor := _many_accessor(model, target)) is not None:
            paths["prefetch_related"].append(accessor)
    return dict(paths)


def _forward_path(model: type[Model], target: type[Model], depth: int = 3) -> str | None:
    frontier: list[tuple[type[Model], str]] = [(model, "")]
    for _ in range(depth):
        following: list[tuple[type[Model], str]] = []
        for current, prefix in frontier:
            for field in current._meta.concrete_fields:
                related = field.related_model
                if not (field.many_to_one or field.one_to_one) or not isinstance(related, type):
                    continue
                path = f"{prefix}__{field.name}" if prefix else field.name
                if related is target:
                    return path
                following.append((related, path))
        frontier = following
    return None


def _many_accessor(model: type[Model], target: type[Model]) -> str | None:
    for field in model._meta.many_to_many:
        if field.related_model is target:
            return field.name
    for relation in model._meta.related_objects:
        if relation.related_model is target and (relation.one_to_many or relation.many_to_many):
            accessor = relation.get_accessor_name()
            if accessor:
                return accessor
    return None
