"""The streaming CSV export action added to every change list."""

import csv
import datetime
import io
from decimal import Decimal
from typing import TYPE_CHECKING, Any, cast

import pytest
from django.contrib import admin
from django.contrib.auth.models import User
from django.http import HttpRequest, StreamingHttpResponse
from django.test import Client, RequestFactory
from django.utils.html import format_html
from django.utils.translation import override

from kora import compat
from kora.augment import AugmentationEngine
from kora.augment.features.csv_export import (
    ACTION_NAME,
    escape_formula,
    format_value,
    kora_export_csv,
)
from kora.augment.registry import default_registry
from kora.conf import KoraSettings
from tests.conftest import grant
from tests.testapp.models import Category, Order, Product

if TYPE_CHECKING:
    from collections.abc import Iterator

pytestmark = pytest.mark.django_db

CHANGELIST = "/admin/testapp/product/"


def _request(user: User, path: str = CHANGELIST) -> HttpRequest:
    request = RequestFactory().get(path)
    request.user = user
    return request


def _actions(model_admin: Any, request: HttpRequest) -> dict[str, Any]:
    location = compat.default_action_location()
    return compat.parent_actions(model_admin, request, location)


def _rows(response: Any) -> list[list[str]]:
    assert isinstance(response, StreamingHttpResponse)
    content = b"".join(cast("Iterator[bytes]", response.streaming_content)).decode("utf-8")
    assert content.startswith("\ufeff")
    return list(csv.reader(io.StringIO(content[1:])))


@pytest.fixture
def products() -> list[Product]:
    books = Category.objects.create(name="Books", slug="books")
    return [
        Product.objects.create(
            name="=HYPERLINK(1)",
            sku="a",
            category=books,
            price=Decimal("-5.00"),
            status="published",
        ),
        Product.objects.create(name="Plain", sku="b", category=books, price=Decimal("12.50")),
    ]


def _export(client: Client, pks: list[int]) -> Any:
    return client.post(CHANGELIST, {"action": ACTION_NAME, "_selected_action": pks})


def test_action_is_offered_with_a_formatted_description(
    client: Client, superuser: User, products: list[Product]
) -> None:
    client.force_login(superuser)
    html = client.get(CHANGELIST).content.decode()
    assert f'value="{ACTION_NAME}"' in html
    assert "Export selected products as CSV" in html


def test_export_through_the_change_list(
    client: Client, superuser: User, products: list[Product]
) -> None:
    client.force_login(superuser)
    response = _export(client, [p.pk for p in products])
    assert response["Content-Type"] == "text/csv; charset=utf-8"
    disposition = response["Content-Disposition"]
    assert disposition.startswith('attachment; filename="product-')
    assert disposition.endswith('.csv"')
    rows = _rows(response)
    assert rows[0] == ["Name", "Category", "Price", "Status"]
    assert sorted(rows[1:]) == [
        ["'=HYPERLINK(1)", "Books", "-5.00", "Published"],
        ["Plain", "Books", "12.50", "Draft"],
    ]


def test_streaming_runs_no_query_before_iteration(
    superuser: User, django_assert_num_queries: Any
) -> None:
    category = Category.objects.create(name="Books", slug="books")
    Product.objects.bulk_create(
        Product(name=f"p{i}", sku=f"s{i}", category=category, price=1) for i in range(10_000)
    )
    model_admin = compat.get_registry(admin.site)[Product]
    with django_assert_num_queries(0):
        response = kora_export_csv(model_admin, _request(superuser), Product.objects.all())
    assert len(_rows(response)) == 10_001  # one query per chunk, FK joined


def test_values_are_rendered_for_spreadsheets() -> None:
    with override("en"):
        assert format_value(None, True) == "Yes"
        assert format_value(None, False) == "No"
    assert format_value(None, None) == ""
    assert format_value(None, -3) == "-3"
    assert format_value(None, datetime.date(2026, 1, 2)) == "2026-01-02"
    assert format_value(None, datetime.time(8, 30)) == "08:30:00"
    aware = datetime.datetime(2026, 1, 2, 3, 4, tzinfo=datetime.timezone.utc)
    assert format_value(None, aware) == "2026-01-02T03:04:00+00:00"
    assert format_value(None, format_html("<b>{}</b> &amp; co", "=1")) == "'=1 & co"
    assert format_value(Order._meta.get_field("status"), "cancelled") == "Cancelled"


@pytest.mark.parametrize("text", ["=1+1", "+1", "-1", "@SUM(A1)", "\tx", "\rx"])
def test_formulas_are_neutralised(text: str) -> None:
    assert escape_formula(text) == f"'{text}"
    assert escape_formula(f"a{text}") == f"a{text}"


def test_action_needs_the_view_permission(staff_user: User) -> None:
    model_admin = compat.get_registry(admin.site)[Product]
    assert ACTION_NAME in _actions(model_admin, _request(grant(staff_user, "view_product")))
    adder = grant(User.objects.create_user("adder", is_staff=True), "add_product")
    assert ACTION_NAME not in _actions(model_admin, _request(adder))


def test_no_action_in_popups_or_when_actions_are_disabled(
    superuser: User, monkeypatch: pytest.MonkeyPatch
) -> None:
    model_admin = compat.get_registry(admin.site)[Product]
    assert _actions(model_admin, _request(superuser, f"{CHANGELIST}?_popup=1")) == {}
    monkeypatch.setattr(model_admin, "actions", None)
    assert _actions(model_admin, _request(superuser)) == {}


def test_existing_action_with_the_same_name_is_kept(superuser: User) -> None:
    def kora_export_csv(model_admin: Any, request: Any, queryset: Any) -> None:
        """Developer's own action."""

    site = admin.AdminSite(name="csv_test")
    site.register(Product, type("P", (admin.ModelAdmin,), {"actions": [kora_export_csv]}))
    AugmentationEngine(default_registry(), KoraSettings()).augment_site(site)
    action = _actions(compat.get_registry(site)[Product], _request(superuser))[ACTION_NAME]
    func = action.func if compat.ACTIONS_HAVE_LOCATION else action[0]
    assert func is kora_export_csv


@pytest.mark.parametrize(
    ("attrs", "settings"),
    [
        ({"get_actions": lambda self, request, action_location=None: {}}, KoraSettings()),
        ({"kora_disabled_features": ["csv_export"]}, KoraSettings()),
        ({}, KoraSettings(disabled_features=frozenset({"csv_export"}))),
    ],
    ids=["customised", "admin-opt-out", "settings-opt-out"],
)
def test_feature_is_skipped(attrs: dict[str, Any], settings: KoraSettings) -> None:
    site = admin.AdminSite(name="csv_test")
    site.register(Product, type("P", (admin.ModelAdmin,), attrs))
    (result,) = AugmentationEngine(default_registry(), settings).augment_site(site)
    assert "csv_export" not in result.features


def test_change_form_shows_no_export_and_no_warning(
    client: Client, superuser: User, products: Any
) -> None:
    client.force_login(superuser)
    response = client.get(f"{CHANGELIST}{products[0].pk}/change/")  # filterwarnings = error
    assert response.status_code == 200
    assert ACTION_NAME not in response.content.decode()
