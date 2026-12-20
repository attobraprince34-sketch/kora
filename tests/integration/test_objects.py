"""One object: the related objects panel and the quick look (kora.objects and their views)."""

import datetime
import json
import logging
import re
from decimal import Decimal
from types import SimpleNamespace
from typing import Any

import pytest
from django.contrib import admin
from django.contrib.admin import AdminSite
from django.contrib.auth.models import Group, User
from django.test import Client, RequestFactory, override_settings

from kora.conf import KoraSettings
from kora.objects import MAX_FIELDS, related_groups
from kora.objects.peek import MAX_RELATED, _change_url
from kora.objects.related import _labels
from kora.ui import build_ui_context
from tests.conftest import grant
from tests.testapp.admin import CustomerAdmin, OrderAdmin
from tests.testapp.models import Category, Customer, Order, OrderLine, Product, Shipment, Tag

RELATED = "/admin/kora/related/"
PEEK = "/admin/kora/peek/"
NOW = datetime.datetime(2026, 12, 1, 9, 30, tzinfo=datetime.timezone.utc)

pytestmark = pytest.mark.django_db


@pytest.fixture
def customer() -> Customer:
    customer = Customer.objects.create(first_name="Ada", last_name="L", email="ada@example.com")
    for status in ("pending", "paid", "cancelled"):
        Order.objects.create(
            customer=customer, placed_at=NOW, status=status, total=Decimal("12.50")
        )
    return customer


def _get(client: Client, url: str, **params: str) -> Any:
    return client.get(url, params)


# --- Related objects ---------------------------------------------------------------------


def test_related_counts_through_the_related_admin(
    client: Client, superuser: User, customer: Customer
) -> None:
    client.force_login(superuser)
    response = _get(client, RELATED, model="testapp.customer", id=str(customer.pk))
    assert response.status_code == 200
    (orders,) = response.json()["groups"]
    # OrderAdmin.get_queryset hides cancelled orders: they are not counted.
    assert orders == {
        "label": "Orders",
        "count": 2,
        "url": f"/admin/testapp/order/?customer__id__exact={customer.pk}",
        "addUrl": f"/admin/testapp/order/add/?customer={customer.pk}",
    }


def test_the_filtered_list_shows_the_same_objects(
    client: Client, superuser: User, customer: Customer
) -> None:
    client.force_login(superuser)
    response = client.get(f"/admin/testapp/order/?customer__id__exact={customer.pk}")
    assert response.status_code == 200
    assert response.context["cl"].result_count == 2


def test_related_respects_permissions(
    client: Client, staff_user: User, customer: Customer
) -> None:
    client.force_login(grant(staff_user, "view_customer"))
    assert _get(client, RELATED, model="testapp.customer", id=str(customer.pk)).json() == {
        "groups": []
    }

    client.force_login(grant(staff_user, "view_customer", "view_order"))
    (orders,) = _get(client, RELATED, model="testapp.customer", id=str(customer.pk)).json()[
        "groups"
    ]
    assert orders["count"] == 2
    assert orders["addUrl"] == ""


def test_hidden_relations_and_inlines_are_skipped(
    rf: RequestFactory, superuser: User, monkeypatch: pytest.MonkeyPatch
) -> None:
    category = Category.objects.create(name="Books", slug="books")
    product = Product.objects.create(name="P", sku="p", category=category, price=1)
    request = rf.get("/")
    request.user = superuser
    site_admin = admin.site._registry
    # OrderLine.product has related_name="+": no group on products.
    assert related_groups(request, admin.site, site_admin[Product], product) == []

    customer = Customer.objects.create(first_name="A", last_name="B", email="a@example.com")
    order = Order.objects.create(customer=customer, placed_at=NOW)
    Shipment.objects.create(order=order, shipped_on=NOW.date())
    labels = [
        group.label for group in related_groups(request, admin.site, site_admin[Order], order)
    ]
    assert labels == ["Order lines", "Shipments"]

    class ShipmentInline(admin.TabularInline):
        model = Shipment

    monkeypatch.setattr(OrderAdmin, "inlines", [ShipmentInline])
    groups = related_groups(request, admin.site, site_admin[Order], order)
    assert [group.label for group in groups] == ["Order lines"]


def test_order_lines_have_a_group(rf: RequestFactory, superuser: User) -> None:
    customer = Customer.objects.create(first_name="A", last_name="B", email="a@example.com")
    category = Category.objects.create(name="Books", slug="books")
    product = Product.objects.create(name="P", sku="p", category=category, price=1)
    order = Order.objects.create(customer=customer, placed_at=NOW)
    OrderLine.objects.create(order=order, product=product, unit_price=1)
    request = rf.get("/")
    request.user = superuser
    groups = related_groups(request, admin.site, admin.site._registry[Order], order)
    assert [(g.label, g.count) for g in groups] == [("Order lines", 1), ("Shipments", 0)]


def test_a_relation_that_fails_is_skipped(
    rf: RequestFactory,
    superuser: User,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    category = Category.objects.create(name="Books", slug="books")
    Tag.objects.create(label="t", category=category)

    def broken(self: Any, request: Any) -> Any:
        raise RuntimeError

    monkeypatch.setattr(type(admin.site._registry[Product]), "get_queryset", broken)
    request = rf.get("/")
    request.user = superuser
    with caplog.at_level(logging.ERROR, logger="kora"):
        groups = related_groups(request, admin.site, admin.site._registry[Category], category)
    assert [(g.label, g.count) for g in groups] == [("Tags", 1)]
    assert "could not count Products" in caplog.text


def test_labels_name_the_field_when_a_model_points_twice() -> None:
    def rel(plural: str, field: str) -> Any:
        meta = SimpleNamespace(verbose_name_plural=plural)
        return SimpleNamespace(
            related_model=SimpleNamespace(_meta=meta), field=SimpleNamespace(verbose_name=field)
        )

    relations = [
        rel("orders", "billing customer"),
        rel("orders", "shipping customer"),
        rel("notes", "customer"),
    ]
    assert _labels(relations) == [
        "Orders (billing customer)",
        "Orders (shipping customer)",
        "Notes",
    ]


# --- Quick look ---------------------------------------------------------------------------


def test_peek_shows_the_change_form_fields(
    client: Client, superuser: User, customer: Customer
) -> None:
    order = customer.orders.get(status="paid")
    client.force_login(superuser)
    response = _get(client, PEEK, model="testapp.order", id=str(order.pk))
    assert response.status_code == 200
    data = response.json()
    assert data["title"] == f"Order #{order.pk}"
    assert data["url"] == f"/admin/testapp/order/{order.pk}/change/"
    fields = {field["label"]: field["value"] for field in data["fields"]}
    assert fields["Customer"] == "Ada L"
    assert fields["Status"] == "Paid"
    assert fields["Total"] == "12.50"
    assert "Placed at" in fields


def test_peek_hides_secrets_and_reads_booleans_and_many_to_many(
    client: Client, superuser: User
) -> None:
    groups = [Group.objects.create(name=f"Group {index:02}") for index in range(MAX_RELATED + 1)]
    superuser.groups.set(groups)
    client.force_login(superuser)
    data = _get(client, PEEK, model="auth.user", id=str(superuser.pk)).json()
    fields = {field["label"]: field["value"] for field in data["fields"]}
    assert "Password" not in fields
    assert fields["Active"] == "Yes"
    assert fields["Groups"].startswith("Group 00, Group 01")
    assert fields["Groups"].endswith(", …")
    assert fields["User permissions"] == "-"


def test_peek_reads_admin_methods_and_survives_broken_fields(
    client: Client,
    superuser: User,
    customer: Customer,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    def loyal(obj: Customer) -> bool:
        return True

    def html(obj: Customer) -> str:
        return "<b>bold</b>"

    def broken(obj: Customer) -> str:
        raise RuntimeError

    loyal.boolean = True  # type: ignore[attr-defined]  # Django's display attribute
    methods = {
        "loyal": staticmethod(loyal),
        "html": staticmethod(html),
        "broken": staticmethod(broken),
    }
    for name, method in methods.items():
        monkeypatch.setattr(CustomerAdmin, name, method, raising=False)
    monkeypatch.setattr(
        CustomerAdmin, "fields", ("first_name", "loyal", "html", "broken"), raising=False
    )
    monkeypatch.setattr(CustomerAdmin, "readonly_fields", ("loyal", "html", "broken"))
    client.force_login(superuser)
    with caplog.at_level(logging.ERROR, logger="kora"):
        data = _get(client, PEEK, model="testapp.customer", id=str(customer.pk)).json()
    assert [(f["label"], f["value"]) for f in data["fields"]] == [
        ("First name", "Ada"),
        ("Loyal", "Yes"),
        ("Html", "bold"),
    ]
    assert "could not show broken" in caplog.text


def test_peek_caps_the_fields(
    client: Client, superuser: User, customer: Customer, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(CustomerAdmin, "fields", ("first_name",) * (MAX_FIELDS + 5), raising=False)
    client.force_login(superuser)
    data = _get(client, PEEK, model="testapp.customer", id=str(customer.pk)).json()
    assert len(data["fields"]) == MAX_FIELDS


# --- Access rules shared by both endpoints ----------------------------------------------------


@pytest.mark.parametrize("url", [RELATED, PEEK])
def test_access_rules(
    url: str, client: Client, staff_user: User, superuser: User, customer: Customer
) -> None:
    cancelled = customer.orders.get(status="cancelled")
    assert (
        client.get(url, {"model": "testapp.customer", "id": str(customer.pk)}).status_code == 302
    )  # login
    client.force_login(staff_user)
    assert (
        client.get(url, {"model": "testapp.customer", "id": str(customer.pk)}).status_code == 403
    )
    client.force_login(superuser)
    cases = [
        ({"model": "testapp.nothing", "id": "1"}, 404),
        ({"model": "testapp.supplier", "id": "1"}, 404),  # not registered
        ({"model": "testapp.customer", "id": "999999"}, 404),
        ({"model": "testapp.customer", "id": "not-a-number"}, 404),
        ({"model": "testapp.order", "id": str(cancelled.pk)}, 404),  # hidden by get_queryset
        ({"model": "testapp.customer"}, 400),
        ({"model": "customer", "id": "1"}, 400),
        ({"model": "testapp.customer", "id": "1", "extra": "x"}, 400),
        ({"model": "testapp.customer", "id": "x" * 256}, 400),
    ]
    for params, status in cases:
        assert client.get(url, params).status_code == status, params


@pytest.mark.parametrize("url", [RELATED, PEEK])
def test_object_level_view_permission(
    url: str, client: Client, superuser: User, customer: Customer, monkeypatch: pytest.MonkeyPatch
) -> None:
    def no_object(self: Any, request: Any, obj: Any = None) -> bool:
        return obj is None

    monkeypatch.setattr(CustomerAdmin, "has_view_permission", no_object)
    monkeypatch.setattr(CustomerAdmin, "has_change_permission", no_object)
    client.force_login(superuser)
    assert (
        client.get(url, {"model": "testapp.customer", "id": str(customer.pk)}).status_code == 403
    )


@pytest.mark.parametrize(("url", "setting"), [(RELATED, "related_objects"), (PEEK, "quick_peek")])
def test_settings_turn_the_endpoints_off(
    url: str, setting: str, client: Client, superuser: User, customer: Customer
) -> None:
    client.force_login(superuser)
    with override_settings(KORA={setting: False}):
        assert (
            client.get(url, {"model": "testapp.customer", "id": str(customer.pk)}).status_code
            == 404
        )


# --- Pages -------------------------------------------------------------------------------------


def _json(html: str, element_id: str) -> Any:
    match = re.search(
        rf'<script id="{element_id}" type="application/json">(.*?)</script>', html, re.S
    )
    assert match, element_id
    return json.loads(match.group(1))


def test_the_change_page_has_the_panel(
    client: Client, superuser: User, customer: Customer
) -> None:
    client.force_login(superuser)
    html = client.get(f"/admin/testapp/customer/{customer.pk}/change/").content.decode()
    assert f'data-kora-related data-model="testapp.customer" data-id="{customer.pk}"' in html
    assert _json(html, "kora-related-data")["url"] == RELATED


@pytest.mark.parametrize(
    "path", ["/admin/testapp/customer/add/", "/admin/testapp/customer/{pk}/change/?_popup=1"]
)
def test_no_panel_on_add_pages_and_popups(
    client: Client, superuser: User, customer: Customer, path: str
) -> None:
    client.force_login(superuser)
    assert "data-kora-related" not in client.get(path.format(pk=customer.pk)).content.decode()


def test_the_change_list_has_the_quick_look(
    client: Client, superuser: User, customer: Customer
) -> None:
    client.force_login(superuser)
    html = client.get("/admin/testapp/order/").content.decode()
    assert 'data-kora-peek data-model="testapp.order"' in html
    assert _json(html, "kora-peek-data")["url"] == PEEK
    assert "data-kora-peek" not in client.get("/admin/testapp/order/?_popup=1").content.decode()


@override_settings(KORA={"related_objects": False, "quick_peek": False})
def test_settings_remove_the_panel_and_the_quick_look(
    client: Client, superuser: User, customer: Customer
) -> None:
    client.force_login(superuser)
    assert (
        "data-kora-related"
        not in client.get(f"/admin/testapp/customer/{customer.pk}/change/").content.decode()
    )
    assert "data-kora-peek" not in client.get("/admin/testapp/order/").content.decode()


def test_a_site_without_kora_urls_gets_neither(rf: RequestFactory, superuser: User) -> None:
    request = rf.get("/")
    request.user = superuser
    context = build_ui_context(AdminSite(name="elsewhere"), KoraSettings(), request)
    assert "related" not in context
    assert "peek" not in context


def test_peek_without_a_change_url(customer: Customer) -> None:
    assert _change_url(AdminSite(name="elsewhere"), customer) == ""
