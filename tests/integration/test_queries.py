"""N+1 queries disappear from change lists with foreign keys."""

import datetime
from typing import Any

import pytest
from django.contrib import admin
from django.contrib.auth.models import User
from django.core.cache import cache
from django.db import connection
from django.test.utils import CaptureQueriesContext

from kora import compat
from kora.augment import AugmentationEngine, default_registry
from kora.conf import KoraSettings
from tests.testapp.models import Customer, Order, Shipment, Supplier


def _make_shipments(count: int) -> None:
    start = Customer.objects.count()
    for i in range(start, start + count):
        customer = Customer.objects.create(
            first_name="C", last_name=str(i), email=f"c{i}@example.com"
        )
        order = Order.objects.create(
            customer=customer, placed_at=datetime.datetime.now(datetime.timezone.utc)
        )
        supplier = Supplier.objects.create(name=f"S{i}")
        Shipment.objects.create(order=order, supplier=supplier, shipped_on=datetime.date.today())


def _changelist_queries(model_admin: Any, rf: Any, user: User) -> int:
    request = rf.get("/")
    request.user = user
    with CaptureQueriesContext(connection) as ctx:
        model_admin.changelist_view(request).render()
    return len(ctx.captured_queries)


def _admin_for(model: type, admin_class: type, *, kora: bool) -> Any:
    site = admin.AdminSite(name="queries_test")
    site.register(model, admin_class)
    if kora:
        AugmentationEngine(default_registry(), KoraSettings()).augment_site(site)
    return compat.get_registry(site)[model]


def _counts(model_admin: Any, rf: Any, user: User) -> tuple[int, int]:
    """Queries for 1 then 10 rows, each with an empty cache (row estimates are cached)."""
    _make_shipments(1)
    cache.clear()
    few = _changelist_queries(model_admin, rf, user)
    _make_shipments(9)
    cache.clear()
    return few, _changelist_queries(model_admin, rf, user)


@pytest.mark.django_db
def test_nullable_fk_in_list_display_has_no_n_plus_one(rf: Any, superuser: User) -> None:
    admin_class = type(
        "ShipmentAdmin", (admin.ModelAdmin,), {"list_display": ("id", "order", "supplier")}
    )
    few, many = _counts(_admin_for(Shipment, admin_class, kora=True), rf, superuser)
    assert few == many


@pytest.mark.django_db
@pytest.mark.skipif(
    compat.DJANGO_VERSION >= (6, 1), reason="Django 6.1+ joins nullable FKs of list_display itself"
)
def test_without_kora_nullable_fk_causes_n_plus_one(rf: Any, superuser: User) -> None:
    admin_class = type(
        "ShipmentAdmin", (admin.ModelAdmin,), {"list_display": ("id", "order", "supplier")}
    )
    few, many = _counts(_admin_for(Shipment, admin_class, kora=False), rf, superuser)
    assert many == few + 9


@pytest.mark.django_db
@pytest.mark.skipif(
    compat.DJANGO_VERSION < (5, 1), reason="list_display lookups (a__b) exist since Django 5.1"
)
@pytest.mark.parametrize("kora", [True, False])
def test_lookup_path_in_list_display(rf: Any, superuser: User, kora: bool) -> None:
    admin_class = type(
        "ShipmentAdmin", (admin.ModelAdmin,), {"list_display": ("id", "order__customer__email")}
    )
    few, many = _counts(_admin_for(Shipment, admin_class, kora=kora), rf, superuser)
    if kora:
        assert few == many
    else:
        assert many > few


@pytest.mark.django_db
def test_project_shipment_list_through_the_client(client: Any, superuser: User) -> None:
    client.force_login(superuser)
    _make_shipments(1)
    cache.clear()
    with CaptureQueriesContext(connection) as few:
        assert client.get("/admin/testapp/shipment/").status_code == 200
    _make_shipments(9)
    cache.clear()
    with CaptureQueriesContext(connection) as many:
        assert client.get("/admin/testapp/shipment/").status_code == 200
    assert len(few) == len(many)
