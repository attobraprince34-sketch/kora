"""The Excel export action added to every change list."""

import io
import zipfile
from decimal import Decimal
from typing import Any, cast
from xml.etree import ElementTree as ET

import pytest
from django.contrib import admin
from django.contrib.auth.models import User
from django.http import FileResponse, HttpRequest
from django.test import Client, RequestFactory

from kora import compat
from kora.augment import AugmentationEngine
from kora.augment.features.csv_export import typed_cell, typed_value
from kora.augment.features.xlsx_export import ACTION_NAME, CONTENT_TYPE, kora_export_xlsx
from kora.augment.registry import default_registry
from kora.conf import KoraSettings
from tests.conftest import grant
from tests.testapp.models import Category, Order, Product

pytestmark = pytest.mark.django_db

CHANGELIST = "/admin/testapp/product/"
NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def _request(user: User, path: str = CHANGELIST) -> HttpRequest:
    request = RequestFactory().get(path)
    request.user = user
    return request


def _actions(model_admin: Any, request: HttpRequest) -> dict[str, Any]:
    return compat.parent_actions(model_admin, request, compat.default_action_location())


def _cells(response: Any) -> list[list[tuple[str, str]]]:
    """(type, text) of each cell of the exported sheet."""
    assert isinstance(response, FileResponse)
    content = b"".join(cast("Any", response.streaming_content))
    response.close()
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        sheet = ET.fromstring(archive.read("xl/worksheets/sheet1.xml"))  # noqa: S314 - our own output
        workbook = ET.fromstring(archive.read("xl/workbook.xml"))  # noqa: S314 - our own output
    assert workbook.find(".//m:sheet", NS).get("name") == "Products"  # type: ignore[union-attr]
    return [
        [(c.get("t", "n"), "".join(c.itertext())) for c in row.iterfind("m:c", NS)]
        for row in sheet.iterfind(".//m:row", NS)
    ]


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


def test_export_through_the_change_list(
    client: Client, superuser: User, products: list[Product]
) -> None:
    client.force_login(superuser)
    html = client.get(CHANGELIST).content.decode()
    assert f'value="{ACTION_NAME}"' in html
    assert "Export selected products as Excel" in html

    pks = [p.pk for p in products]
    response = client.post(CHANGELIST, {"action": ACTION_NAME, "_selected_action": pks})
    assert response["Content-Type"] == CONTENT_TYPE
    disposition = response["Content-Disposition"]
    assert disposition.startswith('attachment; filename="product-')
    assert disposition.endswith('.xlsx"')
    rows = _cells(response)
    header = [("inlineStr", t) for t in ("Name", "Category", "Price", "Status")]
    assert rows[0] == header
    assert sorted(rows[1:]) == [
        [
            ("inlineStr", "=HYPERLINK(1)"),
            ("inlineStr", "Books"),
            ("n", "-5.00"),
            ("inlineStr", "Published"),
        ],
        [("inlineStr", "Plain"), ("inlineStr", "Books"), ("n", "12.50"), ("inlineStr", "Draft")],
    ]


def test_one_query_whatever_the_rows(superuser: User, django_assert_num_queries: Any) -> None:
    category = Category.objects.create(name="Books", slug="books")
    Product.objects.bulk_create(
        Product(name=f"p{i}", sku=f"s{i}", category=category, price=1) for i in range(5000)
    )
    model_admin = compat.get_registry(admin.site)[Product]
    with django_assert_num_queries(1):  # one cursor read in chunks, category joined
        response = kora_export_xlsx(model_admin, _request(superuser), Product.objects.all())
    assert len(_cells(response)) == 5001


def test_values_keep_their_type() -> None:
    assert typed_value(None, True) is True
    assert typed_value(None, Decimal("1.5")) == Decimal("1.5")
    assert typed_value(Order._meta.get_field("status"), "cancelled") == "Cancelled"


def test_action_needs_the_view_permission(staff_user: User) -> None:
    model_admin = compat.get_registry(admin.site)[Product]
    assert ACTION_NAME in _actions(model_admin, _request(grant(staff_user, "view_product")))
    adder = grant(User.objects.create_user("adder", is_staff=True), "add_product")
    assert ACTION_NAME not in _actions(model_admin, _request(adder))


def test_no_action_in_popups(superuser: User) -> None:
    model_admin = compat.get_registry(admin.site)[Product]
    assert _actions(model_admin, _request(superuser, f"{CHANGELIST}?_popup=1")) == {}


@pytest.mark.parametrize(
    ("attrs", "settings"),
    [
        ({"get_actions": lambda self, request, action_location=None: {}}, KoraSettings()),
        ({"kora_disabled_features": ["xlsx_export"]}, KoraSettings()),
        ({}, KoraSettings(disabled_features=frozenset({"xlsx_export"}))),
    ],
    ids=["customised", "admin-opt-out", "settings-opt-out"],
)
def test_feature_is_skipped(attrs: dict[str, Any], settings: KoraSettings) -> None:
    site = admin.AdminSite(name="xlsx_test")
    site.register(Product, type("P", (admin.ModelAdmin,), attrs))
    (result,) = AugmentationEngine(default_registry(), settings).augment_site(site)
    assert "xlsx_export" not in result.features


def test_unreadable_cells_are_empty(superuser: User) -> None:
    category = Category.objects.create(name="Books", slug="books")
    product = Product.objects.create(name="P", sku="p", category=category, price=1)
    model_admin = compat.get_registry(admin.site)[Product]

    def broken(obj: Product) -> str:
        return obj.missing  # type: ignore[attr-defined, no-any-return]  # raises on purpose

    assert typed_cell(model_admin, product, broken) is None
    assert typed_cell(model_admin, product, "name") == "P"
