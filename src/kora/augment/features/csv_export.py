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


def format_value(field: object, value: object) -> str:
    """Render one value as CSV text: choices by label, booleans as Yes/No, ISO dates."""
    choices = getattr(field, "flatchoices", None)
    if choices:
        value = dict(choices).get(value, value)
    if value is None:
        return ""
    if isinstance(value, bool):
        return gettext("Yes") if value else gettext("No")
    if isinstance(value, (int, float, Decimal)):
        return str(value)  # numbers are never formulas: "-5" stays a number
    if isinstance(value, datetime.datetime) and timezone.is_aware(value):
        return timezone.localtime(value).isoformat()
    if isinstance(value, (datetime.date, datetime.time)):
        return value.isoformat()
    text = str(value)
    if isinstance(value, SafeData):  # HTML built by a list_display callable
        text = html.unescape(strip_tags(text))
    return escape_formula(text)


def _cell(model_admin: ModelAdmin[Any], obj: Model, name: Column) -> str:
    try:
        field, _attr, value = lookup_field(name, obj, model_admin)
    except (AttributeError, ObjectDoesNotExist):
        return ""
    return format_value(field, value)


class _Echo:
    """A file-like object whose ``write`` returns the line: lets ``csv`` stream."""

    def write(self, value: str) -> str:
        return value


def _lines(
    model_admin: ModelAdmin[Any], queryset: QuerySet[Any], names: Sequence[Column]
) -> Iterator[str]:
    writer = csv.writer(_Echo())
    header = [
        escape_formula(capfirst(str(label_for_field(n, queryset.model, model_admin))))
        for n in names
    ]
    yield "\ufeff" + writer.writerow(header)  # BOM: spreadsheets then read UTF-8
    for obj in queryset.iterator(chunk_size=CHUNK_SIZE):
        yield writer.writerow([_cell(model_admin, obj, name) for name in names])


@admin.action(description=gettext_lazy("Export selected %(verbose_name_plural)s as CSV"))
def kora_export_csv(
    model_admin: ModelAdmin[Any], request: HttpRequest, queryset: QuerySet[Any]
) -> StreamingHttpResponse:
    """Stream the selected rows as CSV, with the change list's columns."""
    names: list[Column] = [n for n in model_admin.get_list_display(request) if n != _CHECKBOX]
    paths = select_related_paths(queryset.model, names)
    rows = queryset.select_related(*paths) if paths else queryset
    response = StreamingHttpResponse(
        _lines(model_admin, rows, names), content_type="text/csv; charset=utf-8"
    )
    filename = f"{queryset.model._meta.model_name}-{timezone.localdate():%Y-%m-%d}.csv"
    response["Content-Disposition"] = content_disposition_header(
        as_attachment=True, filename=filename
    )
    return response


class CsvExportMixin(_Base):
    """Add :func:`kora_export_csv` to the actions of users who can view the model."""

    _kora_internal = True

    def get_actions(
        self, request: HttpRequest, action_location: object = compat.default_action_location()
    ) -> dict[str, Any]:
        """Django's actions, plus the CSV export unless actions are disabled."""
        actions = compat.parent_actions(super(), request, action_location)
        if (
            self.actions is None
            or IS_POPUP_VAR in request.GET
            or ACTION_NAME in actions
            or not self.has_view_permission(request)
        ):
            return actions
        action = compat.build_action(self, kora_export_csv, action_location)
        if action is not None:
            actions[ACTION_NAME] = action
        return actions


class CsvExportFeature(Feature):
    """Offer a streaming CSV export on every change list."""

    key: ClassVar[str] = "csv_export"

    def applies(self, ctx: AugmentContext) -> bool:
        """Apply unless the developer customised ``get_actions``."""
        return not is_customised(ctx.admin_class, "get_actions")

    def mixin(self, ctx: AugmentContext) -> type | None:
        """Return :class:`CsvExportMixin`."""
        return CsvExportMixin
