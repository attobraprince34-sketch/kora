from typing import Any, ClassVar

import pytest
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.models import User

from kora.augment.base import (
    AugmentContext,
    Feature,
    admin_disabled_features,
    any_customised,
    is_customised,
)
from kora.augment.registry import FeatureRegistry, default_registry
from kora.conf import KoraSettings
from kora.introspection import build_profile


class Plain(admin.ModelAdmin):
    pass


class WithAttr(admin.ModelAdmin):
    list_display = ("id",)


class WithMethod(admin.ModelAdmin):
    def get_list_display(self, request: Any) -> Any:
        return ("id",)


class Inherited(WithAttr):
    pass


class Mixin:
    list_per_page = 20


class MixinFirst(Mixin, admin.ModelAdmin):
    pass


class MixinAfterDjango(admin.ModelAdmin, Mixin):
    pass


class KoraMixin:
    _kora_internal = True
    list_display = ("kora",)


class KoraGenerated(KoraMixin, Plain):
    _kora_internal = True
    list_display = ("generated",)


@pytest.mark.parametrize(
    ("admin_class", "name", "expected"),
    [
        (Plain, "list_display", False),
        (Plain, "get_queryset", False),
        (WithAttr, "list_display", True),
        (WithMethod, "get_list_display", True),
        (WithMethod, "list_display", False),
        (Inherited, "list_display", True),
        (MixinFirst, "list_per_page", True),
        (MixinAfterDjango, "list_per_page", False),  # Django's value shadows the mixin
        (KoraGenerated, "list_display", False),  # Kora's own classes are not customisations
        (UserAdmin, "list_display", True),  # third-party admins count as customised
        (Plain, "kora_unknown_attribute", False),
    ],
)
def test_is_customised(admin_class: type, name: str, expected: bool) -> None:
    assert is_customised(admin_class, name) is expected


def test_any_customised() -> None:
    assert any_customised(WithMethod, "list_display", "get_list_display")
    assert not any_customised(Plain, "list_display", "get_list_display")


class _Dummy(Feature):
    key: ClassVar[str] = "dummy"

    def applies(self, ctx: AugmentContext) -> bool:
        return True


def _ctx(admin_class: type, settings: KoraSettings | None = None) -> AugmentContext:
    return AugmentContext(
        User, admin_class, build_profile(User), settings or KoraSettings(), admin.site
    )


def test_feature_default_hooks_contribute_nothing() -> None:
    ctx = _ctx(Plain)
    assert _Dummy().mixin(ctx) is None
    assert _Dummy().attrs(ctx) == {}


def test_registry_rejects_duplicated_keys() -> None:
    with pytest.raises(ValueError, match="Duplicated"):
        FeatureRegistry([_Dummy(), _Dummy()])


def test_default_registry_order() -> None:
    assert default_registry().keys == (
        "smart_list_display",
        "image_thumbnails",
        "select_related",
        "estimated_count",
        "fk_autocomplete",
        "inline_fk_autocomplete",
        "image_preview",
        "csv_export",
        "xlsx_export",
        "date_range_filter",
    )


def test_enabled_for_respects_settings_and_admin() -> None:
    registry = default_registry()
    settings = KoraSettings(disabled_features=frozenset({"select_related", "fk_autocomplete"}))
    assert [f.key for f in registry.enabled_for(_ctx(Plain, settings))] == [
        "smart_list_display",
        "image_thumbnails",
        "estimated_count",
        "inline_fk_autocomplete",
        "image_preview",
        "csv_export",
        "xlsx_export",
        "date_range_filter",
    ]

    class OptOut(admin.ModelAdmin):
        kora_disabled_features = ("smart_list_display", "estimated_count")

    assert [f.key for f in registry.enabled_for(_ctx(OptOut))] == [
        "image_thumbnails",
        "select_related",
        "fk_autocomplete",
        "inline_fk_autocomplete",
        "image_preview",
        "csv_export",
        "xlsx_export",
        "date_range_filter",
    ]
    assert [f.key for f in registry.enabled_for(_ctx(OptOut, settings))] == [
        "image_thumbnails",
        "inline_fk_autocomplete",
        "image_preview",
        "csv_export",
        "xlsx_export",
        "date_range_filter",
    ]


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (["a", "b"], frozenset({"a", "b"})),
        ({"a"}, frozenset({"a"})),
        ("select_related", frozenset()),
        ([1], frozenset()),
        (None, frozenset()),
    ],
)
def test_admin_disabled_features(value: object, expected: frozenset[str]) -> None:
    admin_class = type("A", (admin.ModelAdmin,), {"kora_disabled_features": value})
    assert admin_disabled_features(admin_class) == expected
