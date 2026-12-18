"""Large foreign keys in inlines (``inline_fk_autocomplete``) and their search endpoint."""

import logging
from typing import Any

import pytest
from django.contrib import admin
from django.contrib.admin.widgets import AutocompleteSelect, ForeignKeyRawIdWidget
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied
from django.forms import Select
from django.test import RequestFactory, override_settings

from kora import compat
from kora.augment import AugmentationEngine
from kora.augment.features import inline_fk_autocomplete
from kora.augment.features.inline_fk_autocomplete import augmented_inline
from kora.augment.registry import default_registry
from kora.conf import KoraSettings
from kora.db import counting
from kora.search.fk_search import FkSearchQuery, search_related
from tests.conftest import grant
from tests.testapp.models import Category, Order, OrderLine, Product

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("_exact_counts")]


@pytest.fixture
def _exact_counts(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(counting, "estimate_rows", lambda model, using: None)


@pytest.fixture(autouse=True)
def _fresh_cache(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(inline_fk_autocomplete, "_SUBCLASSES", {})


@pytest.fixture
def products() -> None:
    category = Category.objects.create(name="Books", slug="books")
    for index in range(3):
        Product.objects.create(name=f"P{index}", sku=f"p{index}", category=category, price=1)


class LineInline(admin.TabularInline):
    model = OrderLine


def _site(
    inline: type = LineInline,
    parent_attrs: dict[str, Any] | None = None,
    settings: KoraSettings | None = None,
    product_admin: bool = True,
) -> admin.AdminSite:
    site = admin.AdminSite(name="inline_test")
    attrs = {"inlines": [inline], **(parent_attrs or {})}
    site.register(Order, type("OrderAdmin", (admin.ModelAdmin,), attrs))
    if product_admin:
        site.register(
            Product, type("ProductAdmin", (admin.ModelAdmin,), {"search_fields": ["name"]})
        )
    AugmentationEngine(default_registry(), settings or KoraSettings()).augment_site(site)
    return site


def _inline(site: admin.AdminSite, user: User) -> Any:
    request = RequestFactory().get("/")
    request.user = user
    (inline,) = compat.get_registry(site)[Order].get_inline_instances(request)
    widget = inline.get_formset(request)().forms[0].fields["product"].widget
    return inline, getattr(widget, "widget", widget)


@override_settings(KORA={"fk_autocomplete_threshold": 2})
@pytest.mark.usefixtures("products")
def test_large_foreign_keys_of_inlines_get_light_widgets(superuser: User) -> None:
    inline, widget = _inline(_site(), superuser)
    assert type(inline).__name__ == "KoraLineInline"
    assert type(inline).kora_original_class is LineInline
    assert isinstance(widget, AutocompleteSelect)
    _, widget = _inline(_site(product_admin=False), superuser)
    assert isinstance(widget, ForeignKeyRawIdWidget)


@pytest.mark.usefixtures("products")
def test_small_tables_keep_the_select(superuser: User) -> None:
    _, widget = _inline(_site(), superuser)
    assert type(widget) is Select


@pytest.mark.parametrize(
    "attrs",
    [
        {"formfield_for_foreignkey": lambda self, db_field, request, **kw: None},
        {"kora_enabled": False},
        {"kora_disabled_features": ["fk_autocomplete"]},
        {"kora_disabled_features": ["inline_fk_autocomplete"]},
    ],
    ids=["customised", "disabled", "fk-opt-out", "inline-opt-out"],
)
def test_inline_opt_outs_are_respected(attrs: dict[str, Any]) -> None:
    inline = type("Inline", (admin.TabularInline,), {"model": OrderLine, **attrs})
    assert augmented_inline(inline) is inline


def test_inline_without_foreign_keys_is_kept() -> None:
    inline = type("Inline", (admin.TabularInline,), {"model": Category})
    assert augmented_inline(inline) is inline


@pytest.mark.parametrize(
    ("parent_attrs", "settings"),
    [
        ({"get_inlines": lambda self, request, obj: [LineInline]}, KoraSettings()),
        ({}, KoraSettings(disabled_features=frozenset({"fk_autocomplete"}))),
        ({"inlines": []}, KoraSettings()),
    ],
    ids=["customised-get-inlines", "settings-opt-out", "no-inlines"],
)
def test_parent_feature_is_skipped(parent_attrs: dict[str, Any], settings: KoraSettings) -> None:
    site = _site(parent_attrs=parent_attrs, settings=settings)
    features: tuple[str, ...] = getattr(
        type(compat.get_registry(site)[Order]), "kora_features", ()
    )
    assert "inline_fk_autocomplete" not in features


def test_subclass_is_built_once() -> None:
    assert augmented_inline(LineInline) is augmented_inline(LineInline)


def test_failure_keeps_the_original_inline(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def explode(model: type) -> None:
        raise RuntimeError("boom")

    monkeypatch.setattr(inline_fk_autocomplete, "get_profile", explode)
    with caplog.at_level(logging.ERROR, logger="kora"):
        assert augmented_inline(LineInline) is LineInline
    assert "could not augment the inline LineInline" in caplog.text


def _search(user: User, site: admin.AdminSite) -> Any:
    request = RequestFactory().get("/")
    request.user = user
    query = FkSearchQuery("testapp", "orderline", "product", term="", page=1)
    return search_related(request, site, query)


@pytest.mark.usefixtures("products")
def test_search_for_an_unregistered_inline_model_uses_model_permissions(staff_user: User) -> None:
    site = _site()  # OrderLine is only an inline here
    viewer = grant(staff_user, "view_product")
    with pytest.raises(PermissionDenied):
        _search(viewer, site)
    editor = grant(staff_user, "view_product", "change_orderline")
    assert len(_search(editor, site).results) == 3
