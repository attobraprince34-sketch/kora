"""Augmentation engine: improves registered admins through generated subclasses."""

from kora.augment.base import AugmentContext, Feature, is_customised
from kora.augment.engine import AugmentationEngine, AugmentResult
from kora.augment.registry import FeatureRegistry, default_registry

__all__ = [
    "AugmentContext",
    "AugmentResult",
    "AugmentationEngine",
    "Feature",
    "FeatureRegistry",
    "default_registry",
    "is_customised",
]
