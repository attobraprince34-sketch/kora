"""Show a thumbnail of the model's image as the first column of the change list (ADR 0019)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, ClassVar, Final

from django.contrib import admin
from django.utils.text import capfirst

from kora.augment.base import AugmentContext, Feature, any_customised
from kora.images import chosen_image_field, thumbnail_html

if TYPE_CHECKING:
    from collections.abc import Callable

    from django.contrib.admin import ModelAdmin
    from django.contrib.admin.options import _ListDisplayT
    from django.db.models import Model
    from django.http import HttpRequest
    from django.utils.functional import _StrOrPromise as StrOrPromise

    _Base = ModelAdmin[Any]
else:
    _Base = object

COLUMN: Final = "kora_thumbnail"
"""Name of the thumbnail column in ``list_display`` (a method of the generated admin)."""

LINK_ATTR: Final = "kora_link_thumbnail"


def image_field_of_column(model_admin: ModelAdmin[Any], name: object) -> str | None:
    """Return the image field behind ``name`` if it is Kora's thumbnail column, else ``None``.

    Exports use it to write the image path instead of an empty ``<img>`` cell.
    """
    if name != COLUMN:
        return None
    column = getattr(model_admin, COLUMN, None)
    field: str | None = getattr(column, "kora_image_field", None)
    return field


def _thumbnail_column(
    field_name: str, label: StrOrPromise
) -> Callable[[ModelAdmin[Any], Model], str]:
    @admin.display(description=label)
    def kora_thumbnail(self: ModelAdmin[Any], obj: Model) -> str:
        return thumbnail_html(self, obj, field_name)

    kora_thumbnail.kora_image_field = field_name  # type: ignore[attr-defined]  # read by exports
    return kora_thumbnail


class ImageThumbnailsMixin(_Base):
    """Put the thumbnail first and link it, with the next column, to the change page."""

    _kora_internal = True

    def get_list_display(self, request: HttpRequest) -> _ListDisplayT[Any]:
        """Return the columns with the thumbnail first."""
        columns = tuple(super().get_list_display(request))
        return columns if COLUMN in columns else (COLUMN, *columns)

    def get_list_display_links(
        self, request: HttpRequest, list_display: _ListDisplayT[Any]
    ) -> _ListDisplayT[Any]:
        """Link the thumbnail and the object's name, unless the developer chose links."""
        columns = list(list_display)
        if getattr(self, LINK_ATTR, False) and columns[:1] == [COLUMN]:
            return columns[:2]
        return super().get_list_display_links(request, list_display)


class ImageThumbnailsFeature(Feature):
    """Models with an ``ImageField`` and the default columns get a thumbnail column."""

    key: ClassVar[str] = "image_thumbnails"

    def applies(self, ctx: AugmentContext) -> bool:
        """Apply when the columns are Kora's or Django's and the model has an image."""
        if any_customised(ctx.admin_class, "list_display", "get_list_display"):
            return False
        return chosen_image_field(ctx.admin_class, ctx.profile.image_fields) is not None

    def mixin(self, ctx: AugmentContext) -> type:
        """Return :class:`ImageThumbnailsMixin`."""
        return ImageThumbnailsMixin

    def attrs(self, ctx: AugmentContext) -> dict[str, Any]:
        """Return the thumbnail column, labelled with the image field's name."""
        field_name = chosen_image_field(ctx.admin_class, ctx.profile.image_fields)
        if field_name is None:  # pragma: no cover - excluded by applies()
            return {}
        # Kept lazy: the heading follows the language of each request.
        field = ctx.model._meta.get_field(field_name)
        label = capfirst(getattr(field, "verbose_name", field_name))
        links_chosen = any_customised(
            ctx.admin_class, "list_display_links", "get_list_display_links"
        )
        return {
            COLUMN: _thumbnail_column(field_name, label),
            LINK_ATTR: not links_chosen,
        }
