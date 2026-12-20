"""The augmentation engine on real admins: opt-outs, customisations, failures."""

import logging
from typing import Any, ClassVar

import pytest
from django.contrib import admin
from django.contrib.auth.admin import GroupAdmin, UserAdmin
from django.contrib.auth.models import Group, User
from django.test import Client

from kora import bootstrap, compat
from kora.augment import AugmentationEngine, AugmentContext, Feature, FeatureRegistry
from kora.augment.features.select_related import SelectRelatedFeature, SelectRelatedMixin
from kora.augment.features.smart_list_display import SmartListDisplayFeature
from kora.augment.registry import default_registry
from kora.conf import KoraSettings
from tests.testapp.admin import (
    FragileTagAdmin,
    OrderAdmin,
    OrderLineAdmin,
    ProductAdmin,
    ShipmentAdmin,
)
from tests.testapp.models import Customer, Order, OrderLine, Product, Shipment, Tag


def _engine(settings: KoraSettings | None = None, registry: FeatureRegistry | None = None):
    return AugmentationEngine(registry or default_registry(), settings or KoraSettings())


def _site(model: type, admin_class: type = admin.ModelAdmin) -> admin.AdminSite:
    site = admin.AdminSite(name="augment_test")
    site.register(model, admin_class)
    return site


def _registered(site: admin.AdminSite, model: type) -> Any:
    return compat.get_registry(site)[model]


# ------------------------------------------------------------------ the project's admin.site


@pytest.fixture
def results() -> dict[str, Any]:
    return {r.label: r for r in bootstrap.ensure_augmented(admin.site)}


def test_every_project_admin_is_processed(results: dict[str, Any]) -> None:
    assert set(results) == {m._meta.label for m in compat.get_registry(admin.site)}


@pytest.mark.parametrize(("model", "original"), [(User, UserAdmin), (Group, GroupAdmin)])
def test_contrib_auth_admins_are_augmented(
    results: dict[str, Any], model: type, original: type
) -> None:
    generated: Any = type(_registered(admin.site, model))
    assert issubclass(generated, original)
    assert generated.kora_original_class is original
    assert generated.kora_features == ("estimated_count", "csv_export", "xlsx_export")


def test_generated_subclass_identity() -> None:
    shipment_admin = _registered(admin.site, Shipment)
    generated = type(shipment_admin)
    assert generated.__name__ == "KoraShipmentAdmin"
    assert generated.kora_original_class is ShipmentAdmin
    assert generated.__module__ == ShipmentAdmin.__module__
    assert isinstance(shipment_admin, ShipmentAdmin)


def test_customised_admin_keeps_its_behaviour(results: dict[str, Any]) -> None:
    order_admin = _registered(admin.site, Order)
    assert isinstance(order_admin, OrderAdmin)
    assert "select_related" not in results["testapp.Order"].features
    assert "smart_list_display" not in results["testapp.Order"].features
    assert order_admin.list_display == ("id", "customer", "status", "total")
    assert order_admin.list_select_related == ("customer",)


def test_customised_list_display_is_kept_but_relations_are_joined() -> None:
    product_admin = _registered(admin.site, Product)
    generated: Any = type(product_admin)
    assert isinstance(product_admin, ProductAdmin)
    assert generated.kora_features == (
        "select_related",
        "estimated_count",
        "fk_autocomplete",
        "csv_export",
        "xlsx_export",
    )
    assert product_admin.list_display == ProductAdmin.list_display


def test_default_list_display_is_improved() -> None:
    assert _registered(admin.site, Customer).list_display == ("__str__", "is_vip", "created_at")


def test_opt_out_is_respected(results: dict[str, Any]) -> None:
    assert results["testapp.OrderLine"].status == "opted_out"
    assert type(_registered(admin.site, OrderLine)) is OrderLineAdmin


def test_failing_admin_is_kept_and_logged(caplog: pytest.LogCaptureFixture) -> None:
    site = _site(Tag, FragileTagAdmin)
    with caplog.at_level(logging.ERROR, logger="kora"):
        (result,) = _engine().augment_site(site)
    assert result.status == "failed"
    assert type(_registered(site, Tag)) is FragileTagAdmin
    assert "could not augment the admin of testapp.Tag" in caplog.text


@pytest.mark.parametrize(
    "url",
    [
        "/admin/testapp/tag/",
        "/admin/testapp/tag/add/",
        "/admin/testapp/customer/",
        "/admin/testapp/shipment/",
        "/admin/testapp/orderline/",
    ],
)
def test_project_pages_still_work(client: Client, superuser: User, url: str) -> None:
    client.force_login(superuser)
    assert client.get(url).status_code == 200


def test_augmentation_is_idempotent() -> None:
    first = type(_registered(admin.site, Customer))
    results = {r.label: r for r in bootstrap.ensure_augmented(admin.site)}
    assert results["testapp.Customer"].status == "already_augmented"
    assert type(_registered(admin.site, Customer)) is first


# ------------------------------------------------------------------ settings and opt-outs


def test_globally_disabled_feature() -> None:
    site = _site(Customer)
    settings = KoraSettings(disabled_features=frozenset({"smart_list_display"}))
    (result,) = _engine(settings).augment_site(site)
    assert result.features == ("estimated_count", "csv_export", "xlsx_export")
    assert _registered(site, Customer).list_display == ("__str__",)


def test_admin_disabled_feature() -> None:
    admin_class = type("A", (admin.ModelAdmin,), {"kora_disabled_features": ["select_related"]})
    site = _site(Shipment, admin_class)
    (result,) = _engine().augment_site(site)
    assert result.features == (
        "smart_list_display",
        "estimated_count",
        "fk_autocomplete",
        "csv_export",
        "xlsx_export",
    )


def test_kora_date_field_is_used_by_features() -> None:
    admin_class = type("A", (admin.ModelAdmin,), {"kora_date_field": "updated_at"})
    site = _site(Order, admin_class)
    _engine().augment_site(site)
    assert _registered(site, Order).list_display[-1] == "updated_at"


# ------------------------------------------------------------------ never override


@pytest.mark.parametrize(
    ("feature_key", "model", "customisation"),
    [
        ("smart_list_display", Customer, {"list_display": ("email",)}),
        ("smart_list_display", Customer, {"get_list_display": lambda self, request: ("email",)}),
        ("select_related", Shipment, {"list_select_related": ("order",)}),
        pytest.param(
            "select_related",
            Shipment,
            {"list_select_related": True},
            marks=pytest.mark.filterwarnings(
                "ignore:Setting ModelAdmin.list_select_related to True is deprecated"
            ),
        ),
        ("select_related", Shipment, {"get_list_select_related": lambda self, request: ()}),
        ("select_related", Shipment, {"get_changelist": lambda self, request, **kw: None}),
        ("select_related", Shipment, {"get_changelist_instance": lambda self, request: None}),
    ],
)
def test_customisation_disables_the_feature(
    feature_key: str, model: type, customisation: dict[str, Any]
) -> None:
    admin_class = type("Custom", (admin.ModelAdmin,), customisation)
    site = _site(model, admin_class)
    (result,) = _engine().augment_site(site)
    assert feature_key not in result.features
    registered = _registered(site, model)
    for name, value in customisation.items():
        assert getattr(type(registered), name) is value


# ------------------------------------------------------------------ failure isolation


class _Broken(Feature):
    key: ClassVar[str] = "broken"

    def applies(self, ctx: AugmentContext) -> bool:
        raise RuntimeError("boom")


class _InvalidColumns(Feature):
    key: ClassVar[str] = "invalid_columns"

    def applies(self, ctx: AugmentContext) -> bool:
        return True

    def attrs(self, ctx: AugmentContext) -> dict[str, Any]:
        return {"list_display": ("does_not_exist",)}


def test_broken_feature_is_skipped(caplog: pytest.LogCaptureFixture) -> None:
    registry = FeatureRegistry([_Broken(), SmartListDisplayFeature()])
    site = _site(Customer)
    with caplog.at_level(logging.ERROR, logger="kora"):
        (result,) = _engine(registry=registry).augment_site(site)
    assert result.features == ("smart_list_display",)
    assert "feature 'broken' failed" in caplog.text


def test_augmentation_introducing_check_errors_is_reverted(
    caplog: pytest.LogCaptureFixture,
) -> None:
    site = _site(Customer)
    original = _registered(site, Customer)
    with caplog.at_level(logging.WARNING, logger="kora"):
        (result,) = _engine(registry=FeatureRegistry([_InvalidColumns()])).augment_site(site)
    assert result.status == "reverted"
    assert _registered(site, Customer) is original
    assert "admin.E108" in caplog.text


def test_unchanged_when_no_feature_applies() -> None:
    site = _site(Customer)
    registry = FeatureRegistry([SelectRelatedFeature()])  # Customer has no foreign key
    (result,) = _engine(registry=registry).augment_site(site)
    assert result.status == "unchanged"


def test_select_related_falls_back_on_error(
    monkeypatch: pytest.MonkeyPatch, rf: Any, superuser: User, caplog: pytest.LogCaptureFixture
) -> None:
    def explode(*args: object) -> tuple[str, ...]:
        raise RuntimeError("boom")

    monkeypatch.setattr("kora.augment.features.select_related.select_related_paths", explode)
    model_admin = _registered(admin.site, Shipment)
    assert isinstance(model_admin, SelectRelatedMixin)
    request = rf.get("/")
    request.user = superuser
    with caplog.at_level(logging.ERROR, logger="kora"):
        assert model_admin.get_list_select_related(request) is False
    assert "could not compute select_related" in caplog.text


# ------------------------------------------------------------------ bootstrap hooks


def test_get_urls_triggers_augmentation() -> None:
    site = _site(Customer)
    bootstrap.install(site)
    bootstrap.install(site)  # idempotent: wrapped once
    assert type(_registered(site, Customer)) is admin.ModelAdmin
    assert site.get_urls()
    assert type(_registered(site, Customer)).__name__ == "KoraModelAdmin"


def test_get_urls_survives_engine_errors(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    site = _site(Customer)
    bootstrap.install(site)

    def explode(site: object) -> None:
        raise RuntimeError("boom")

    monkeypatch.setattr(bootstrap, "ensure_augmented", explode)
    with caplog.at_level(logging.ERROR, logger="kora"):
        assert site.get_urls()
    assert "could not augment the admin site" in caplog.text


def test_other_admin_sites_are_not_hooked() -> None:
    assert not hasattr(_site(Customer), "_kora_installed")


def test_get_urls_survives_kora_url_errors(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    site = _site(Customer)
    bootstrap.install(site)

    def explode(site: object) -> list[object]:
        raise RuntimeError("boom")

    monkeypatch.setattr(bootstrap, "kora_urlpatterns", explode)
    with caplog.at_level(logging.ERROR, logger="kora"):
        names = [getattr(p, "name", None) for p in site.get_urls()]
    assert "kora_fk_search" not in names
    assert "index" in names
    assert "could not build its URLs" in caplog.text


def test_kora_urls_come_first() -> None:
    site = _site(Customer)
    bootstrap.install(site)
    assert getattr(site.get_urls()[0], "name", None) == "kora_fk_search"
