"""Smoke tests: the demo seeds, and every Kora feature answers on its admin.

In ``nox -s example`` Kora comes from the built wheel, so these tests also prove
that the wheel ships its templates, static files and translations.
"""

import hashlib
import os
import zipfile
from io import BytesIO, StringIO
from pathlib import Path
from typing import Any

import pytest
from django.contrib.auth.models import User
from django.contrib.staticfiles import finders
from django.core.management import CommandError, call_command
from django.test import Client
from shop.models import Customer, Order, OrderLine, Product

import kora

pytestmark = pytest.mark.django_db

ORDERS = 300


def _seed(*extra: str) -> str:
    out = StringIO()
    args = ["--orders", str(ORDERS), "--customers", "60", "--products", "700", *extra]
    call_command("seed_demo", *args, stdout=out)
    return out.getvalue()


def _fingerprint() -> str:
    rows = Order.objects.order_by("pk").values_list("customer_id", "status", "total")
    return hashlib.sha256(repr(list(rows)).encode()).hexdigest()


@pytest.fixture
def admin_client(client: Client) -> Client:
    client.force_login(User.objects.create_superuser("admin", "admin@example.com", "admin"))
    return client


@pytest.fixture(autouse=True)
def _media(settings: Any, tmp_path: Path) -> None:
    """The seed draws product images: keep them out of the project folder."""
    settings.MEDIA_ROOT = tmp_path / "media"


@pytest.fixture
def seeded() -> None:
    _seed()


def test_kora_is_the_installed_package() -> None:
    if os.environ.get("KORA_EXAMPLE_WHEEL") == "1":
        assert "site-packages" in Path(kora.__file__).parts
    assert finders.find("kora/kora.js") is not None
    assert (Path(kora.__file__).parent / "locale" / "fr" / "LC_MESSAGES" / "django.mo").is_file()


def test_no_missing_migration() -> None:
    call_command("makemigrations", "--check", "--dry-run", stdout=StringIO())


def test_seed_is_deterministic_and_consistent() -> None:
    assert f"Created {ORDERS:,} orders." in _seed()
    first = _fingerprint()
    assert Order.objects.count() == ORDERS
    assert Customer.objects.count() == 60
    assert Product.objects.count() == 700
    order = Order.objects.prefetch_related("lines").first()
    assert order is not None
    assert order.total == sum(line.quantity * line.unit_price for line in order.lines.all())
    with pytest.raises(CommandError):
        _seed()
    _seed("--reset")
    assert _fingerprint() == first
    assert OrderLine.objects.create(order=order, product=Product.objects.first(), unit_price=1)


@pytest.mark.usefixtures("seeded")
def test_dashboard_and_widgets(admin_client: Client) -> None:
    html = admin_client.get("/admin/").content.decode()
    assert "kora-dashboard" in html
    widget_urls = sorted(set(_attributes(html, "data-kora-widget")))
    assert len(widget_urls) >= 4
    for url in widget_urls:
        response = admin_client.get(url)
        assert response.status_code == 200, url
        assert "kind" in response.json()


@pytest.mark.usefixtures("seeded")
@pytest.mark.parametrize("model", ["category", "customer", "product", "order"])
def test_change_lists_and_forms(admin_client: Client, model: str) -> None:
    assert admin_client.get(f"/admin/shop/{model}/").status_code == 200
    assert admin_client.get(f"/admin/shop/{model}/add/").status_code == 200


@pytest.mark.usefixtures("seeded")
def test_inline_uses_an_autocomplete_for_the_700_products(admin_client: Client) -> None:
    order = Order.objects.order_by("pk").first()
    assert order is not None
    html = admin_client.get(f"/admin/shop/order/{order.pk}/change/").content.decode()
    assert 'class="admin-autocomplete' in html
    select = html.split('name="lines-0-product"')[1].split("</select>")[0]
    assert select.count("<option") == 1  # only the selected product, not 700


@pytest.mark.usefixtures("seeded")
def test_palette_search_and_exports(admin_client: Client) -> None:
    customer = Customer.objects.order_by("pk").first()
    assert customer is not None
    results = admin_client.get("/admin/kora/search/", {"q": customer.email}).json()["results"]
    assert results[0]["url"] == f"/admin/shop/customer/{customer.pk}/change/"

    pks = list(Order.objects.values_list("pk", flat=True)[:5])
    response = admin_client.post(
        "/admin/shop/order/", {"action": "kora_export_csv", "_selected_action": pks}
    )
    lines = b"".join(response.streaming_content).decode("utf-8-sig").splitlines()
    assert len(lines) == 6

    response = admin_client.post(
        "/admin/shop/order/", {"action": "kora_export_xlsx", "_selected_action": pks}
    )
    with zipfile.ZipFile(BytesIO(b"".join(response.streaming_content))) as workbook:
        sheet = workbook.read("xl/worksheets/sheet1.xml").decode()
    response.close()
    assert sheet.count("<row ") == 6


@pytest.mark.usefixtures("seeded")
def test_products_show_their_image(admin_client: Client, settings: Any) -> None:
    product = Product.objects.order_by("pk").first()
    assert product is not None
    assert product.image.name.startswith("products/")
    assert (Path(settings.MEDIA_ROOT) / product.image.name).read_bytes()[:4] == b"\x89PNG"
    assert Product.objects.filter(image="").count() == 700 // 20
    html = admin_client.get("/admin/shop/product/").content.decode()
    assert f'class="kora-thumb" src="/media/{product.image.name}"' in html


@pytest.mark.usefixtures("seeded")
def test_french(admin_client: Client) -> None:
    html = admin_client.get("/admin/", headers={"accept-language": "fr"}).content.decode()
    assert "Bonjour, admin" in html


def _attributes(html: str, name: str) -> list[str]:
    marker = f'{name}="'
    return [chunk.split('"', 1)[0] for chunk in html.split(marker)[1:]]
