"""Preview images on change forms, in the admin's own forms and in its inlines (ADR 0019).

Django's ``AdminFileWidget`` shows the file name only. Kora swaps it, field by field,
for :class:`KoraImageInput`, which renders Django's own markup below a preview of the
stored image; a small script previews a newly chosen file before it is saved. Any
other widget (``formfield_overrides``, a ``widget`` passed by the developer) is kept.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any, ClassVar

from django.contrib.admin.widgets import AdminFileWidget
from django.db import models

from kora.augment.base import (
    AugmentContext,
    Feature,
    admin_disabled_features,
    is_customised,
)
from kora.augment.features.inline_fk_autocomplete import kora_inline_subclass
from kora.images import file_url
from kora.introspection import get_profile

if TYPE_CHECKING:
    from django import forms
    from django.contrib.admin import ModelAdmin
    from django.contrib.admin.options import InlineModelAdmin
    from django.http import HttpRequest

    _Base = ModelAdmin[Any]
    InlineClass = type[InlineModelAdmin[Any, Any]]
else:
    _Base = object

logger = logging.getLogger("kora")

FEATURE_KEY = "image_preview"
_SUBCLASSES: dict[type, Any] = {}


class KoraImageInput(AdminFileWidget):
    """Django's admin file input, below a preview of the stored image."""

    template_name = "kora/widgets/image_input.html"

    def get_context(self, name: str, value: Any, attrs: dict[str, Any] | None) -> dict[str, Any]:  # noqa: ANN401 - Django's widget API
        """Add ``kora_preview_url``: the stored image's URL, if any and safe."""
        context = super().get_context(name, value, attrs)
        context["widget"]["kora_preview_url"] = file_url(value)
        return context


def preview_widget(formfield: forms.Field | None) -> forms.Field | None:
    """Give ``formfield`` a :class:`KoraImageInput` if it uses Django's plain file widget."""
    if formfield is not None and type(formfield.widget) is AdminFileWidget:
        widget = KoraImageInput(attrs=formfield.widget.attrs)
        widget.is_required = formfield.widget.is_required
        formfield.widget = widget
    return formfield


class ImagePreviewMixin(_Base):
    """Preview the images of the admin's own form."""

    _kora_internal = True

    def formfield_for_dbfield(
        self,
        db_field: models.Field[Any, Any],
        request: HttpRequest,
        **kwargs: Any,  # noqa: ANN401 - mirrors Django's signature
    ) -> forms.Field | None:
        """Django's form field; image fields get the preview widget."""
        formfield = super().formfield_for_dbfield(db_field, request, **kwargs)
        if isinstance(db_field, models.ImageField):
            return preview_widget(formfield)
        return formfield


def _has_images(model: type[models.Model] | None) -> bool:
    return model is not None and bool(get_profile(model).image_fields)


def _eligible(inline_class: type) -> bool:
    model: type[models.Model] | None = getattr(inline_class, "model", None)
    return (
        model is not None
        and not issubclass(inline_class, ImagePreviewMixin)
        and getattr(inline_class, "kora_enabled", True) is not False
        and FEATURE_KEY not in admin_disabled_features(inline_class)
        and not is_customised(inline_class, "formfield_for_dbfield")
        and _has_images(model)
    )


def augmented_inline(inline_class: InlineClass) -> InlineClass:
    """Return ``Kora<Inline>`` previewing images for an eligible inline, else the class.

    The class may already be Kora's (``inline_fk_autocomplete``): it is wrapped again.
    """
    cached: InlineClass | None = _SUBCLASSES.get(inline_class)
    if cached is not None:
        return cached
    result = inline_class
    try:
        if _eligible(inline_class):
            result = kora_inline_subclass(ImagePreviewMixin, inline_class)
    except Exception:
        logger.exception("Kora could not augment the inline %s.", inline_class.__qualname__)
    _SUBCLASSES[inline_class] = result
    return result


class InlinesImagePreviewMixin(_Base):
    """Preview the images of the admin's inlines."""

    _kora_internal = True

    def get_inlines(self, request: HttpRequest, obj: models.Model | None) -> list[InlineClass]:
        """Django's inlines, each replaced by its Kora subclass when eligible."""
        return [augmented_inline(inline) for inline in super().get_inlines(request, obj)]


class FormAndInlinesImagePreviewMixin(ImagePreviewMixin, InlinesImagePreviewMixin):
    """Preview the images of the admin's form and of its inlines."""

    _kora_internal = True


class ImagePreviewFeature(Feature):
    """Preview images on the change form of models, and of inlines, that have some."""

    key: ClassVar[str] = FEATURE_KEY

    @staticmethod
    def _own_images(ctx: AugmentContext) -> bool:
        return bool(ctx.profile.image_fields) and not is_customised(
            ctx.admin_class, "formfield_for_dbfield"
        )

    @staticmethod
    def _inlines(ctx: AugmentContext) -> bool:
        if is_customised(ctx.admin_class, "get_inlines"):
            return False
        inlines = getattr(ctx.admin_class, "inlines", ())
        return any(_has_images(getattr(inline, "model", None)) for inline in inlines)

    def applies(self, ctx: AugmentContext) -> bool:
        """Apply when the form or the inlines may show images the developer left as is."""
        return self._own_images(ctx) or self._inlines(ctx)

    def mixin(self, ctx: AugmentContext) -> type:
        """Return the mixin for the form, the inlines, or both."""
        own, inlines = self._own_images(ctx), self._inlines(ctx)
        if own and inlines:
            return FormAndInlinesImagePreviewMixin
        return ImagePreviewMixin if own else InlinesImagePreviewMixin
