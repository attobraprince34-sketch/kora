"""Replace the default ``list_display = ("__str__",)`` with useful columns."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, ClassVar

from kora.augment.base import AugmentContext, Feature, any_customised

if TYPE_CHECKING:
    from kora.introspection import ModelProfile

MAX_EXTRA_COLUMNS = 4


def smart_columns(profile: ModelProfile) -> tuple[str, ...]:
    """Columns added after ``__str__``: first FK, choices, boolean, then the date field."""
    candidates = [
        profile.foreign_keys[0].name if profile.foreign_keys else None,
        profile.choice_fields[0] if profile.choice_fields else None,
        profile.boolean_fields[0] if profile.boolean_fields else None,
        profile.date_field.name if profile.date_field else None,
    ]
    unique = dict.fromkeys(name for name in candidates if name)
    return tuple(unique)[:MAX_EXTRA_COLUMNS]


class SmartListDisplayFeature(Feature):
    """Show introspected columns when the developer kept Django's default."""

    key: ClassVar[str] = "smart_list_display"

    def applies(self, ctx: AugmentContext) -> bool:
        """Apply when ``list_display`` is Django's default and there is something to add."""
        if any_customised(ctx.admin_class, "list_display", "get_list_display"):
            return False
        return bool(smart_columns(ctx.profile))

    def attrs(self, ctx: AugmentContext) -> dict[str, Any]:
        """Return the new ``list_display``."""
        return {"list_display": ("__str__", *smart_columns(ctx.profile))}
