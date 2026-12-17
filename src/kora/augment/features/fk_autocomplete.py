"""Render foreign keys to large tables without loading every row (ADR 0006)."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any, ClassVar

from django.contrib.admin.widgets import AutocompleteSelect, ForeignKeyRawIdWidget
from django.db import router

from kora import compat
from kora.augment.base import AugmentContext, Feature, any_customised
from kora.conf import get_settings
from kora.db.counting import approximate_count

if TYPE_CHECKING:
    from django import forms
    from django.contrib.admin import ModelAdmin
    from django.db.models import ForeignKey
    from django.http import HttpRequest

    _Base = ModelAdmin[Any]
else:
    _Base = object

logger = logging.getLogger("kora")


class KoraAutocompleteSelect(AutocompleteSelect):
    """Django's autocomplete widget, served by Kora's search endpoint.

    Used when the related admin has no ``search_fields``: Kora then searches the
    fields found by introspection, with the same permission checks.
    """

    url_name = "%s:kora_fk_search"


def _is_handled_by_developer(
    model_admin: ModelAdmin[Any], db_field: ForeignKey[Any, Any], request: HttpRequest
) -> bool:
    return (
        db_field.name in model_admin.get_autocomplete_fields(request)
        or db_field.name in model_admin.raw_id_fields
        or db_field.name in model_admin.radio_fields
    )


def choose_fk_widget(
    model_admin: ModelAdmin[Any],
    db_field: ForeignKey[Any, Any],
    request: HttpRequest,
    using: str | None,
) -> forms.Widget | None:
    """Return the widget to use for ``db_field``, or ``None`` to keep Django's select."""
    if _is_handled_by_developer(model_admin, db_field, request):
        return None
    related = db_field.remote_field.model
    db = using or router.db_for_read(related)
    if approximate_count(related, db) <= get_settings().fk_autocomplete_threshold:
        return None
    site = model_admin.admin_site
    related_admin = compat.get_registry(site).get(related)
    if related_admin is None or not related_admin.has_view_permission(request):
        return ForeignKeyRawIdWidget(db_field.remote_field, site, using=db)
    if related_admin.get_search_fields(request):
        return AutocompleteSelect(db_field, site, using=db)
    return KoraAutocompleteSelect(db_field, site, using=db)


class FkAutocompleteMixin(_Base):
    """Pick a lightweight widget for large foreign keys, per request."""

    _kora_internal = True

    def formfield_for_foreignkey(
        self,
        db_field: ForeignKey[Any, Any],
        request: HttpRequest,
        **kwargs: Any,  # noqa: ANN401 - mirrors Django's signature
    ) -> forms.ModelChoiceField[Any] | None:
        """Inject Kora's widget, then let Django build the field as usual."""
        if "widget" not in kwargs:
            try:
                widget = choose_fk_widget(self, db_field, request, kwargs.get("using"))
            except Exception:
                logger.exception("Kora could not choose a widget for %s.", db_field)
                widget = None
            if widget is not None:
                kwargs["widget"] = widget
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


class FkAutocompleteFeature(Feature):
    """Add :class:`FkAutocompleteMixin` to admins of models with foreign keys."""

    key: ClassVar[str] = "fk_autocomplete"

    def applies(self, ctx: AugmentContext) -> bool:
        """Apply to models with FKs unless ``formfield_for_foreignkey`` is customised."""
        return bool(ctx.profile.foreign_keys) and not any_customised(
            ctx.admin_class, "formfield_for_foreignkey"
        )

    def mixin(self, ctx: AugmentContext) -> type:
        """Return :class:`FkAutocompleteMixin`."""
        return FkAutocompleteMixin
