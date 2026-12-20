"""An "Export as Excel" action on every change list: a real ``.xlsx`` file.

Same columns and rules as the CSV export (:mod:`kora.augment.features.csv_export`),
written by :mod:`kora.xlsx` with the standard library only. Numbers, booleans,
dates and times stay typed, so the spreadsheet can sum and sort them; text is
stored as inline strings, which spreadsheets never evaluate (no formula
injection). The file is built in a temporary file on disk: memory stays flat.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, ClassVar, Final

from django.contrib import admin
from django.http import FileResponse
from django.utils.text import capfirst
from django.utils.translation import gettext_lazy

from kora import compat
from kora.augment.base import AugmentContext, Feature, is_customised
from kora.augment.features.csv_export import (
    CHUNK_SIZE,
    add_export,
    export_columns,
    export_filename,
    headers,
    typed_cell,
    with_relations,
)
from kora.xlsx import write_xlsx

if TYPE_CHECKING:
    from collections.abc import Iterator, Sequence

    from django.contrib.admin import ModelAdmin
    from django.db.models import QuerySet
    from django.http import HttpRequest

    from kora.augment.features.csv_export import Column, Typed

    _Base = ModelAdmin[Any]
else:
    _Base = object

ACTION_NAME: Final = "kora_export_xlsx"
CONTENT_TYPE: Final = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _rows(
    model_admin: ModelAdmin[Any], queryset: QuerySet[Any], names: Sequence[Column]
) -> Iterator[list[Typed]]:
    for obj in queryset.iterator(chunk_size=CHUNK_SIZE):
        yield [typed_cell(model_admin, obj, name) for name in names]


@admin.action(description=gettext_lazy("Export selected %(verbose_name_plural)s as Excel"))
def kora_export_xlsx(
    model_admin: ModelAdmin[Any], request: HttpRequest, queryset: QuerySet[Any]
) -> FileResponse:
    """Send the selected rows as an Excel workbook, with the change list's columns."""
    model = queryset.model
    names = export_columns(model_admin, request)
    workbook = write_xlsx(
        headers(model_admin, model, names),
        _rows(model_admin, with_relations(queryset, names), names),
        title=str(capfirst(model._meta.verbose_name_plural)),
    )
    return FileResponse(
        workbook,
        as_attachment=True,
        filename=export_filename(model, "xlsx"),
        content_type=CONTENT_TYPE,
    )


class XlsxExportMixin(_Base):
    """Add :func:`kora_export_xlsx` to the actions of users who can view the model."""

    _kora_internal = True

    def get_actions(
        self, request: HttpRequest, action_location: object = compat.default_action_location()
    ) -> dict[str, Any]:
        """Django's actions, plus the Excel export unless actions are disabled."""
        actions = compat.parent_actions(super(), request, action_location)
        return add_export(self, request, action_location, actions, kora_export_xlsx)


class XlsxExportFeature(Feature):
    """Offer an Excel export on every change list."""

    key: ClassVar[str] = "xlsx_export"

    def applies(self, ctx: AugmentContext) -> bool:
        """Apply unless the developer customised ``get_actions``."""
        return not is_customised(ctx.admin_class, "get_actions")

    def mixin(self, ctx: AugmentContext) -> type | None:
        """Return :class:`XlsxExportMixin`."""
        return XlsxExportMixin
