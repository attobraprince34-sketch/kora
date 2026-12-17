"""Large foreign keys: widget selection and Kora's secured search endpoint."""

import datetime
import logging
from typing import Any

import pytest
from django.contrib import admin
from django.contrib.admin.widgets import AutocompleteSelect, ForeignKeyRawIdWidget
from django.contrib.auth.models import User
from django.forms import Select
from django.test import Client, override_settings

from kora import compat
from kora.augment.features import fk_autocomplete
from kora.augment.features.fk_autocomplete import KoraAutocompleteSelect
from kora.db import counting
from tests.conftest import grant
from tests.testapp.models import Category, Customer, Order, Product, Shipment, Supplier, Tag

URL = "/admin/kora/fk-search/"
NOW = datetime.datetime(2026, 1, 1, tzinfo=datetime.timezone.utc)

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("rows", "_exact_counts")]


@pytest.fixture
def _exact_counts(monkeypatch: pytest.MonkeyPatch) -> None:
    """Count rows exactly: catalog statistics depend on earlier tests and autovacuum.

    Test transactions roll back, but PostgreSQL may analyse a table meanwhile and
    record ``reltuples = 0``. Estimates are covered by ``tests/db``.
    """
    monkeypatch.setattr(counting, "estimate_rows", lambda model, using: None)


@pytest.fixture
def rows() -> dict[str, Any]:
    customer = Customer.objects.create(first_name="Ada", last_name="L", email="ada@example.com")
    orders = {
        status: Order.objects.create(customer=customer, placed_at=NOW, status=status)
        for status in ["pending", "paid", "shipped", "cancelled"]
    }
    for i in range(3):
        Category.objects.create(name=f"Cat {i}", slug=f"cat-{i}")
        Supplier.objects.create(name=f"Supplier {i}")
    return {"orders": orders}


def _widget(model: type, field: str, user: User, rf: Any) -> Any:
    request = rf.get("/")
    request.user = user
    form_field = compat.get_registry(admin.site)[model].get_form(request)().fields[field]
    widget = form_field.widget
    return getattr(widget, "widget", widget)  # unwrap RelatedFieldWidgetWrapper


@override_settings(KORA={"fk_autocomplete_threshold": 2})
@pytest.mark.parametrize(
    ("model", "field", "expected"),
    [
        (Product, "category", AutocompleteSelect),  # related admin has search_fields
        (Tag, "category", Select),  # FragileTagAdmin cannot be augmented: stock Django
        (Shipment, "order", KoraAutocompleteSelect),  # related admin without search_fields
        (Shipment, "supplier", ForeignKeyRawIdWidget),  # related model not registered
        (Order, "customer", ForeignKeyRawIdWidget),  # developer's raw_id_fields
    ],
)
def test_widget_for_large_tables(
    model: type, field: str, expected: type, superuser: User, rf: Any
) -> None:
    assert type(_widget(model, field, superuser, rf)) is expected


def test_small_tables_keep_the_select(superuser: User, rf: Any) -> None:
    assert type(_widget(Shipment, "order", superuser, rf)) is Select
    assert type(_widget(Product, "category", superuser, rf)) is Select


@override_settings(KORA={"fk_autocomplete_threshold": 2})
def test_no_view_permission_on_related_model_gives_raw_id(staff_user: User, rf: Any) -> None:
    user = grant(staff_user, "add_shipment", "change_shipment")
    assert type(_widget(Shipment, "order", user, rf)) is ForeignKeyRawIdWidget


@override_settings(KORA={"fk_autocomplete_threshold": 2})
def test_widget_errors_keep_django_select(
    superuser: User, rf: Any, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def explode(*args: object) -> int:
        raise RuntimeError("boom")

    monkeypatch.setattr(fk_autocomplete, "approximate_count", explode)
    with caplog.at_level(logging.ERROR, logger="kora"):
        assert type(_widget(Shipment, "order", superuser, rf)) is Select
    assert "could not choose a widget" in caplog.text


@override_settings(KORA={"fk_autocomplete_threshold": 2})
def test_add_page_renders_kora_widget(client: Client, superuser: User) -> None:
    client.force_login(superuser)
    response = client.get("/admin/testapp/shipment/add/")
    assert response.status_code == 200
    assert URL.encode() in response.content
    assert b"Supplier 0" not in response.content  # no giant <select>


# ------------------------------------------------------------------ search endpoint


def _search(client: Client, **params: str) -> Any:
    query = {"app_label": "testapp", "model_name": "shipment", "field_name": "order", **params}
    return client.get(URL, query)


def _ids(response: Any) -> list[str]:
    return [item["id"] for item in response.json()["results"]]


def test_anonymous_is_redirected_to_login(client: Client) -> None:
    response = _search(client)
    assert response.status_code == 302
    assert "/admin/login/" in response["Location"]


def test_results_respect_limit_choices_to_and_get_queryset(
    client: Client, superuser: User, rows: dict[str, Any]
) -> None:
    client.force_login(superuser)
    response = _search(client)
    assert response.status_code == 200
    orders = rows["orders"]
    # pending: excluded by limit_choices_to; cancelled: excluded by OrderAdmin.get_queryset
    assert _ids(response) == [str(orders["paid"].pk), str(orders["shipped"].pk)]
    assert response.json()["pagination"] == {"more": False}


def test_numeric_term_matches_primary_key(
    client: Client, superuser: User, rows: dict[str, Any]
) -> None:
    client.force_login(superuser)
    paid = rows["orders"]["paid"]
    assert _ids(_search(client, term=str(paid.pk))) == [str(paid.pk)]
    assert _ids(_search(client, term="no-text-field-on-orders")) == []


def test_text_search_on_introspected_fields(client: Client, superuser: User) -> None:
    client.force_login(superuser)
    response = _search(client, model_name="tag", field_name="category", term="cat 1")
    assert [item["text"] for item in response.json()["results"]] == ["Cat 1"]


def test_pagination(client: Client, superuser: User) -> None:
    Category.objects.bulk_create(Category(name=f"Bulk {i}", slug=f"bulk-{i}") for i in range(25))
    client.force_login(superuser)
    first = _search(client, model_name="tag", field_name="category", term="bulk").json()
    second = _search(client, model_name="tag", field_name="category", term="bulk", page="2").json()
    assert (len(first["results"]), first["pagination"]["more"]) == (20, True)
    assert (len(second["results"]), second["pagination"]["more"]) == (5, False)


@pytest.mark.parametrize(
    ("codenames", "status"),
    [
        ((), 403),  # nothing
        (("add_shipment", "change_shipment"), 403),  # cannot view orders
        (("view_order",), 403),  # cannot add/change shipments
        (("view_shipment", "view_order"), 403),  # view-only on the source
        (("add_shipment", "view_order"), 200),
        (("change_shipment", "view_order"), 200),
    ],
)
def test_permissions(
    client: Client, staff_user: User, codenames: tuple[str, ...], status: int
) -> None:
    client.force_login(grant(staff_user, *codenames))
    assert _search(client).status_code == status


@pytest.mark.parametrize(
    "params",
    [
        {"field_name": "shipped_on"},  # not a foreign key
        {"field_name": "missing"},
        {"model_name": "unknown"},
        {
            "app_label": "auth",
            "model_name": "permission",
            "field_name": "content_type",
        },  # source not registered
        {"model_name": "shipment", "field_name": "supplier"},  # related model not registered
    ],
)
def test_invalid_targets_are_forbidden(
    client: Client, superuser: User, params: dict[str, str]
) -> None:
    client.force_login(superuser)
    assert _search(client, **params).status_code == 403


@pytest.mark.parametrize(
    "params",
    [
        {"app_label": ""},
        {"model_name": "shipment;drop"},
        {"field_name": "1abc"},
        {"page": "0"},
        {"page": "101"},
        {"page": "x"},
        {"term": "x" * 101},
    ],
)
def test_malformed_parameters_are_rejected(
    client: Client, superuser: User, params: dict[str, str]
) -> None:
    client.force_login(superuser)
    assert _search(client, **params).status_code == 400


def test_post_is_not_needed_and_csrf_is_kept(client: Client, superuser: User) -> None:
    csrf_client = Client(enforce_csrf_checks=True)
    csrf_client.force_login(superuser)
    query = {"app_label": "testapp", "model_name": "shipment", "field_name": "order"}
    assert csrf_client.post(URL, query).status_code == 403


def test_disallowed_to_field_is_forbidden(
    client: Client, superuser: User, monkeypatch: pytest.MonkeyPatch
) -> None:
    order_admin = compat.get_registry(admin.site)[Order]
    monkeypatch.setattr(order_admin, "to_field_allowed", lambda request, to_field: False)
    client.force_login(superuser)
    assert _search(client).status_code == 403


@override_settings(KORA={"fk_autocomplete_threshold": 2})
def test_explicit_widget_argument_is_respected(superuser: User, rf: Any) -> None:
    request = rf.get("/")
    request.user = superuser
    model_admin = compat.get_registry(admin.site)[Shipment]
    form_field = model_admin.formfield_for_foreignkey(
        Shipment._meta.get_field("order"), request, widget=Select(attrs={"data-mine": "1"})
    )
    assert form_field is not None
    assert type(form_field.widget) is Select  # Kora's widget was not injected
    assert form_field.widget.attrs == {"data-mine": "1"}
