"""Objects that point to an object: one group per relation, counted, with links.

Only relations from models the user may view (``permissions``) are listed, those
already shown as inlines are skipped, and counts go through the related admin's
``get_queryset(request)``: row-level filtering applies. Each count runs in a
savepoint; a failure is logged and the relation is skipped.
"""

from __future__ import annotations

import logging
from collections import Counter
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Final

from django.db import router, transaction
from django.urls import reverse
from django.utils.http import urlencode
from django.utils.text import capfirst

from kora.permissions import visible_model_admins

if TYPE_CHECKING:
    from django.contrib.admin import AdminSite, ModelAdmin
    from django.db.models import Model
    from django.db.models.fields.reverse_related import ForeignObjectRel
    from django.http import HttpRequest

logger = logging.getLogger("kora")

MAX_GROUPS: Final = 12
"""At most this many relations are counted (one query each)."""


@dataclass(frozen=True)
class RelatedGroup:
    """Objects of one relation: the filtered change list and, if allowed, an add form."""

    label: str
    count: int
    url: str
    add_url: str


def _url(site: AdminSite, model: type[Model], view: str, query: dict[str, Any]) -> str:
    name = f"{site.name}:{model._meta.app_label}_{model._meta.model_name}_{view}"
    return f"{reverse(name, current_app=site.name)}?{urlencode(query)}"


def _relations(
    request: HttpRequest, model_admin: ModelAdmin[Any], obj: Model, visible: dict[Any, Any]
) -> list[ForeignObjectRel]:
    inlined = {inline.model for inline in model_admin.get_inline_instances(request, obj)}
    return [
        rel
        for rel in type(obj)._meta.related_objects
        if not rel.hidden and rel.related_model in visible and rel.related_model not in inlined
    ]


def _group(
    request: HttpRequest,
    related_admin: ModelAdmin[Any],
    rel: ForeignObjectRel,
    obj: Model,
    label: str,
) -> RelatedGroup:
    site = related_admin.admin_site
    related_model = related_admin.model
    field = rel.field
    target = field.target_field
    value = getattr(obj, target.attname)
    lookup = f"{field.name}__{target.name}__exact"
    count = related_admin.get_queryset(request).filter(**{lookup: value}).count()
    add_url = ""
    if related_admin.has_add_permission(request):
        add_url = _url(site, related_model, "add", {field.name: value})
    return RelatedGroup(
        label, count, _url(site, related_model, "changelist", {lookup: value}), add_url
    )


def _labels(relations: list[ForeignObjectRel]) -> list[str]:
    """Plural model names, with the field's name when a model points here twice."""
    names = [str(capfirst(rel.related_model._meta.verbose_name_plural)) for rel in relations]
    repeated = Counter(names)
    return [
        f"{name} ({rel.field.verbose_name})" if repeated[name] > 1 else name
        for name, rel in zip(names, relations, strict=True)
    ]


def related_groups(
    request: HttpRequest, site: AdminSite, model_admin: ModelAdmin[Any], obj: Model
) -> list[RelatedGroup]:
    """List the groups of objects pointing to ``obj`` that the user may see, by label."""
    visible = visible_model_admins(request, site)
    relations = _relations(request, model_admin, obj, visible)[:MAX_GROUPS]
    groups = []
    for rel, label in zip(relations, _labels(relations), strict=True):
        try:
            with transaction.atomic(using=router.db_for_read(rel.related_model)):
                related_admin = visible[rel.related_model]
                groups.append(_group(request, related_admin, rel, obj, label))
        except Exception:
            logger.exception("Kora could not count %s of %s.", label, obj._meta.label)
    return sorted(groups, key=lambda group: group.label)
