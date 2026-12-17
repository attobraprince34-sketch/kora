"""Build ``Kora<Admin>`` subclasses of registered admins and swap them in (ADR 0001)."""

from __future__ import annotations

import logging
import types
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal

from kora import compat
from kora.augment.base import KORA_INTERNAL, AugmentContext
from kora.introspection import get_profile

if TYPE_CHECKING:
    from django.contrib.admin import AdminSite, ModelAdmin
    from django.db.models import Model

    from kora.augment.base import AdminClass, Feature
    from kora.augment.registry import FeatureRegistry
    from kora.conf import KoraSettings

logger = logging.getLogger("kora")

Status = Literal["augmented", "unchanged", "already_augmented", "opted_out", "failed", "reverted"]


@dataclass(frozen=True)
class AugmentResult:
    """What happened to one registered admin."""

    label: str
    status: Status
    features: tuple[str, ...] = ()


@dataclass(frozen=True)
class _Contribution:
    key: str
    mixin: type | None
    attrs: dict[str, Any]


def build_subclass(admin_class: AdminClass, contributions: list[_Contribution]) -> AdminClass:
    """Create ``Kora<AdminName>(*mixins, admin_class)`` with the contributed attributes."""
    namespace: dict[str, Any] = {}
    for contribution in contributions:
        namespace.update(contribution.attrs)
    namespace.update(
        {
            "__module__": admin_class.__module__,
            "__qualname__": f"Kora{admin_class.__qualname__}",
            KORA_INTERNAL: True,
            "kora_original_class": admin_class,
            "kora_features": tuple(c.key for c in contributions),
        }
    )
    mixins = tuple(c.mixin for c in contributions if c.mixin is not None)
    subclass: AdminClass = types.new_class(
        f"Kora{admin_class.__name__}",
        (*mixins, admin_class),
        exec_body=lambda ns: ns.update(namespace),
    )
    return subclass


def _serious_check_ids(model_admin: ModelAdmin[Any]) -> set[str | None]:
    return {message.id for message in model_admin.check() if message.is_serious()}


class AugmentationEngine:
    """Apply the enabled features to every admin registered on a site."""

    def __init__(self, registry: FeatureRegistry, settings: KoraSettings) -> None:
        """Use the features of ``registry`` with the project ``settings``."""
        self._registry = registry
        self._settings = settings

    def augment_site(self, site: AdminSite) -> tuple[AugmentResult, ...]:
        """Augment every registered admin; never raises for an individual admin."""
        registered = list(compat.get_registry(site).items())
        return tuple(self.augment_model(site, model, admin) for model, admin in registered)

    def augment_model(
        self, site: AdminSite, model: type[Model], model_admin: ModelAdmin[Any]
    ) -> AugmentResult:
        """Augment one admin, keeping the original on any error."""
        admin_class = type(model_admin)
        label = model._meta.label
        if admin_class.__dict__.get(KORA_INTERNAL, False):
            return AugmentResult(label, "already_augmented", admin_class.kora_features)  # type: ignore[attr-defined]  # set by build_subclass
        if getattr(admin_class, "kora_enabled", True) is False:
            return AugmentResult(label, "opted_out")
        try:
            return self._augment(site, model, model_admin)
        except Exception:
            logger.exception("Kora could not augment the admin of %s; it is left as is.", label)
            return AugmentResult(label, "failed")

    def _augment(
        self, site: AdminSite, model: type[Model], model_admin: ModelAdmin[Any]
    ) -> AugmentResult:
        label = model._meta.label
        ctx = self._context(site, model, type(model_admin))
        contributions = self._contributions(ctx)
        if not contributions:
            return AugmentResult(label, "unchanged")
        candidate = build_subclass(ctx.admin_class, contributions)(model, site)
        keys = tuple(c.key for c in contributions)
        introduced = _serious_check_ids(candidate) - _serious_check_ids(model_admin)
        if introduced:
            logger.warning(
                "Kora left the admin of %s unchanged: features %s would raise checks %s.",
                label,
                keys,
                sorted(map(str, introduced)),
            )
            return AugmentResult(label, "reverted", keys)
        compat.replace_registered_admin(site, model, candidate)
        return AugmentResult(label, "augmented", keys)

    def _context(
        self, site: AdminSite, model: type[Model], admin_class: AdminClass
    ) -> AugmentContext:
        date_field = getattr(admin_class, "kora_date_field", None)
        profile = get_profile(model, date_field if isinstance(date_field, str) else None)
        return AugmentContext(model, admin_class, profile, self._settings, site)

    def _contributions(self, ctx: AugmentContext) -> list[_Contribution]:
        contributions = []
        for feature in self._registry.enabled_for(ctx):
            contribution = self._contribution(feature, ctx)
            if contribution is not None:
                contributions.append(contribution)
        return contributions

    @staticmethod
    def _contribution(feature: Feature, ctx: AugmentContext) -> _Contribution | None:
        try:
            if not feature.applies(ctx):
                return None
            return _Contribution(feature.key, feature.mixin(ctx), feature.attrs(ctx))
        except Exception:
            logger.exception(
                "Kora feature %r failed for %s; skipped.", feature.key, ctx.profile.label
            )
            return None
