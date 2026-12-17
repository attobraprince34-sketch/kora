"""Ordered collection of the available features."""

from __future__ import annotations

from typing import TYPE_CHECKING

from kora.augment.features.csv_export import CsvExportFeature
from kora.augment.features.estimated_count import EstimatedCountFeature
from kora.augment.features.fk_autocomplete import FkAutocompleteFeature
from kora.augment.features.select_related import SelectRelatedFeature
from kora.augment.features.smart_list_display import SmartListDisplayFeature

if TYPE_CHECKING:
    from collections.abc import Iterable

    from kora.augment.base import AugmentContext, Feature


class FeatureRegistry:
    """Features in application order; keys are unique."""

    def __init__(self, features: Iterable[Feature]) -> None:
        """Store ``features``; raise ``ValueError`` on duplicated keys."""
        self._features = tuple(features)
        keys = [feature.key for feature in self._features]
        if len(set(keys)) != len(keys):
            message = f"Duplicated feature keys: {keys}"
            raise ValueError(message)

    @property
    def keys(self) -> tuple[str, ...]:
        """Keys of the registered features, in order."""
        return tuple(feature.key for feature in self._features)

    def enabled_for(self, ctx: AugmentContext) -> tuple[Feature, ...]:
        """Features not disabled by ``KORA["disabled_features"]`` nor by the admin."""
        disabled = ctx.settings.disabled_features | admin_disabled_features(ctx.admin_class)
        return tuple(feature for feature in self._features if feature.key not in disabled)


def admin_disabled_features(admin_class: type) -> frozenset[str]:
    """Read ``kora_disabled_features``; an invalid value disables nothing (see kora.W005)."""
    value = getattr(admin_class, "kora_disabled_features", ())
    if isinstance(value, (list, tuple, set, frozenset)) and all(isinstance(v, str) for v in value):
        return frozenset(value)
    return frozenset()


def default_registry() -> FeatureRegistry:
    """Kora's features. To add one: create a module in ``features/`` and list it here.

    Order matters: ``smart_list_display`` changes the columns that ``select_related``
    then reads at request time.
    """
    return FeatureRegistry(
        [
            SmartListDisplayFeature(),
            SelectRelatedFeature(),
            EstimatedCountFeature(),
            FkAutocompleteFeature(),
            CsvExportFeature(),
        ]
    )
