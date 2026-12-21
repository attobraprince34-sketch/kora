"""A streaming "Export as CSV" action on every change list.

The columns are the change list's own (``get_list_display``), so the export shows
what the user sees. Rows are streamed (``StreamingHttpResponse`` over
``QuerySet.iterator``): memory stays flat whatever the number of rows. Text cells
that a spreadsheet would read as a formula (``= + - @``, tab, carriage return) are
prefixed with ``'`` (CSV injection).
"""

from __future__ import annotations

import csv
import datetime
import html
from decimal import Decimal
from typing import TYPE_CHECKING, Any, ClassVar, Final

from django.contrib import admin
from django.contrib.admin.options import IS_POPUP_VAR
from django.contrib.admin.utils import label_for_field, lookup_field
from django.core.exceptions import ObjectDoesNotExist
from django.http import StreamingHttpResponse
from django.utils import timezone
from django.utils.html import strip_tags
from django.utils.http import content_disposition_header
from django.utils.safestring import SafeData
from django.utils.text import capfirst
from django.utils.translation import gettext, gettext_lazy

from kora import compat
from kora.augment.base import AugmentContext, Feature, is_customised
from kora.augment.features.image_thumbnails import image_field_of_column
from kora.introspection.relations import select_related_paths

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator, Sequence

    from django.contrib.admin import ModelAdmin
    from django.db.models import Model, QuerySet
    from django.http import HttpRequest

    _Base = ModelAdmin[Any]
    Column = str | Callable[..., Any]
else:
    _Base = object

ACTION_NAME: Final = "kora_export_csv"
FORMULA_PREFIXES: Final = ("=", "+", "-", "@", "\t", "\r")
CHUNK_SIZE: Final = 2000
_CHECKBOX: Final = "action_checkbox"


def escape_formula(text: str) -> str:
    """Prefix ``text`` with ``'`` if a spreadsheet would evaluate it as a formula."""
    return f"'{text}" if text.startswith(FORMULA_PREFIXES) else text


Typed = str | int | float | Decimal | bool | datetime.date | datetime.time | None
_PLAIN: Final = (bool, int, float, Decimal, datetime.date, datetime.time)


def typed_value(field: object, value: object) -> Typed:
    """Return one exported value: choices by label, aware date-times in local time, text.

    Numbers, booleans, dates and times keep their type; HTML built by a
    ``list_display`` callable becomes plain text; anything else becomes ``str``.
    """
    choices = getattr(field, "flatchoices", None)
    if choices:
        value = dict(choices).get(value, value)
    if isinstance(value, datetime.datetime) and timezone.is_aware(value):
        return timezone.localtime(value)
    if value is None or isinstance(value, _PLAIN):
        return value
    text = str(value)
    if isinstance(value, SafeData):
        text = html.unescape(strip_tags(text))
    return text


def format_value(field: object, value: object) -> str:
    """Render one value as CSV text: choices by label, booleans as Yes/No, ISO dates."""
    return csv_text(typed_value(field, value))


def csv_text(typed: Typed) -> str:
    """Render a :func:`typed_value` as CSV text."""
    if typed is None:
        return ""
    if isinstance(typed, bool):
        return gettext("Yes") if typed else gettext("No")
    if isinstance(typed, (int, float, Decimal)):
        return str(typed)  # numbers are never formulas: "-5" stays a number
    if isinstance(typed, (datetime.date, datetime.time)):
        return typed.isoformat()
    return escape_formula(typed)


def typed_cell(model_admin: ModelAdmin[Any], obj: Model, name: Column) -> Typed:
    """Return the value of column ``name`` for ``obj``, as :func:`typed_value` does."""
    try:
        field, _attr, value = lookup_field(name, obj, model_admin)
    except (AttributeError, ObjectDoesNotExist):
        return None
    return typed_value(field, value)


def export_columns(model_admin: ModelAdmin[Any], request: HttpRequest) -> list[Column]:
    """Return the change list's columns, without the action checkbox.

    Kora's thumbnail column is exported as its image field: the file's path.
    """
    return [
        image_field_of_column(model_admin, name) or name
        for name in model_admin.get_list_display(request)
        if name != _CHECKBOX
    ]


def headers(
    model_admin: ModelAdmin[Any], model: type[Model], names: Sequence[Column]
) -> list[str]:
    """Return the column headings of the change list."""
    return [str(capfirst(str(label_for_field(n, model, model_admin)))) for n in names]


def with_relations(queryset: QuerySet[Any], names: Sequence[Column]) -> QuerySet[Any]:
    """Return ``queryset`` joining the relations the columns read (no query per row)."""
    paths = select_related_paths(queryset.model, names)
    return queryset.select_related(*paths) if paths else queryset


def export_filename(model: type[Model], extension: str) -> str:
    """Return ``<model>-<local date>.<extension>``."""
    return f"{model._meta.model_name}-{timezone.localdate():%Y-%m-%d}.{extension}"


class _Echo:
    """A file-like object whose ``write`` returns the line: lets ``csv`` stream."""

    def write(self, value: str) -> str:
        return value


def _lines(
    model_admin: ModelAdmin[Any], queryset: QuerySet[Any], names: Sequence[Column]
) -> Iterator[str]:
    writer = csv.writer(_Echo())
    header = [escape_formula(text) for text in headers(model_admin, queryset.model, names)]
    yield "\ufeff" + writer.writerow(header)  # BOM: spreadsheets then read UTF-8
    for obj in queryset.iterator(chunk_size=CHUNK_SIZE):
        yield writer.writerow([csv_text(typed_cell(model_admin, obj, name)) for name in names])


@admin.action(description=gettext_lazy("Export selected %(verbose_name_plural)s as CSV"))
def kora_export_csv(
    model_admin: ModelAdmin[Any], request: HttpRequest, queryset: QuerySet[Any]
) -> StreamingHttpResponse:
    """Stream the selected rows as CSV, with the change list's columns."""
    names = export_columns(model_admin, request)
    response = StreamingHttpResponse(
        _lines(model_admin, with_relations(queryset, names), names),
        content_type="text/csv; charset=utf-8",
    )
    response["Content-Disposition"] = content_disposition_header(
        as_attachment=True, filename=export_filename(queryset.model, "csv")
    )
    return response


def add_export(
    model_admin: ModelAdmin[Any],
    request: HttpRequest,
    action_location: object,
    actions: dict[str, Any],
    function: Callable[..., Any],
) -> dict[str, Any]:
    """Add the export action ``function`` to ``actions``, for users who can view the model.

    Nothing is added when the admin disables actions, in popups, or when an action
    of that name already exists (the developer's own wins).
    """
    name = function.__name__
    if (
        model_admin.actions is None
        or IS_POPUP_VAR in request.GET
        or name in actions
        or not model_admin.has_view_permission(request)
    ):
        return actions
    action = compat.build_action(model_admin, function, action_location)
    if action is not None:
        actions[name] = action
    return actions


class CsvExportMixin(_Base):
    """Add :func:`kora_export_csv` to the actions of users who can view the model."""

    _kora_internal = True

    def get_actions(
        self, request: HttpRequest, action_location: object = compat.default_action_location()
    ) -> dict[str, Any]:
        """Django's actions, plus the CSV export unless actions are disabled."""
        actions = compat.parent_actions(super(), request, action_location)
        return add_export(self, request, action_location, actions, kora_export_csv)


class CsvExportFeature(Feature):
    """Offer a streaming CSV export on every change list."""

    key: ClassVar[str] = "csv_export"

    def applies(self, ctx: AugmentContext) -> bool:
        """Apply unless the developer customised ``get_actions``."""
        return not is_customised(ctx.admin_class, "get_actions")

    def mixin(self, ctx: AugmentContext) -> type | None:
        """Return :class:`CsvExportMixin`."""
        return CsvExportMixin
