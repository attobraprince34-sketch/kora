"""The thumbnail column on change lists of models with an ``ImageField`` (ADR 0019)."""

import csv
import io
from html.parser import HTMLParser
from typing import TYPE_CHECKING, Any, cast

import pytest
from django.contrib import admin
from django.contrib.auth.models import User
from django.core import checks
from django.http import StreamingHttpResponse
from django.test import Client, RequestFactory
from django.utils.translation import override

from kora import compat
from kora.augment import AugmentationEngine
from kora.augment.features.csv_export import kora_export_csv
from kora.augment.features.image_thumbnails import COLUMN
from kora.augment.registry import default_registry
from kora.checks import model_admin_messages
from kora.conf import KoraSettings
from tests.testapp.models import Brand, Customer

if TYPE_CHECKING:
    from collections.abc import Iterator

pytestmark = pytest.mark.django_db

CHANGELIST = "/admin/testapp/brand/"


class _Images(HTMLParser):
    """Collects the ``<img>`` of the results table and the links around them."""

    def __init__(self) -> None:
        super().__init__()
        self.images: list[dict[str, str | None]] = []
        self.links: list[str] = []
        self._in_link = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "a":
            self._in_link = True
        if tag == "img" and ("class", "kora-thumb") in attrs:
            self.images.append(dict(attrs))
            if self._in_link:
                self.links.append(dict(attrs)["src"] or "")

    def handle_endtag(self, tag: str) -> None:
        if tag == "a":
            self._in_link = False


def _augmented(admin_class: type = admin.ModelAdmin, settings: KoraSettings | None = None) -> Any:
    site = admin.AdminSite(name="thumbnails_test")
    site.register(Brand, admin_class)
    (result,) = AugmentationEngine(default_registry(), settings or KoraSettings()).augment_site(
        site
    )
    return result, compat.get_registry(site)[Brand]


def _list_display(model_admin: Any) -> tuple[Any, ...]:
    return tuple(model_admin.get_list_display(RequestFactory().get("/")))


def _page(client: Client, user: User) -> str:
    client.force_login(user)
    response = client.get(CHANGELIST)
    assert response.status_code == 200
    return response.content.decode()


# ------------------------------------------------------------------ the column


def test_thumbnail_comes_first() -> None:
    result, model_admin = _augmented()
    assert "image_thumbnails" in result.features
    assert _list_display(model_admin) == (COLUMN, "__str__")


def test_thumbnail_and_name_link_to_the_object(client: Client, superuser: User) -> None:
    acme = Brand.objects.create(name="Acme", logo="brands/acme.png")
    parser = _Images()
    parser.feed(_page(client, superuser))
    assert parser.images == [
        {
            "class": "kora-thumb",
            "src": "/media/brands/acme.png",
            "alt": "",
            "width": "40",
            "height": "40",
            "loading": "lazy",
            "decoding": "async",
        }
    ]
    assert parser.links == ["/media/brands/acme.png"]
    html = _page(client, superuser)
    assert f'<a href="/admin/testapp/brand/{acme.pk}/change/">Acme</a>' in html


def test_heading_is_the_field_name_in_the_request_language(
    client: Client, superuser: User
) -> None:
    Brand.objects.create(name="Acme", logo="brands/acme.png")
    html = _page(client, superuser)
    assert 'class="sortable column-kora_thumbnail' not in html  # not sortable
    assert "column-kora_thumbnail" in html
    with override("fr"):
        _, model_admin = _augmented()
        assert str(getattr(model_admin, COLUMN).short_description) == "Logo"


def test_row_without_image_shows_the_empty_value(client: Client, superuser: User) -> None:
    plain = Brand.objects.create(name="Plain")
    html = _page(client, superuser)
    assert "kora-thumb" not in html
    link = f'<a href="/admin/testapp/brand/{plain.pk}/change/">-</a>'
    assert f'<th class="field-kora_thumbnail">{link}</th>' in html


def test_no_inline_style(client: Client, superuser: User) -> None:
    Brand.objects.create(name="Acme", logo="brands/acme.png")
    parser = _Images()
    parser.feed(_page(client, superuser))
    assert all("style" not in image for image in parser.images)


def test_no_query_per_row(
    client: Client, superuser: User, django_assert_max_num_queries: Any
) -> None:
    Brand.objects.create(name="One", logo="brands/1.png")
    client.force_login(superuser)
    client.get(CHANGELIST)
    with django_assert_max_num_queries(20) as one:
        client.get(CHANGELIST)
    Brand.objects.bulk_create(Brand(name=f"B{i}", logo=f"brands/{i}.png") for i in range(30))
    with django_assert_max_num_queries(len(one.captured_queries)):
        client.get(CHANGELIST)


# ------------------------------------------------------------------ choosing the image


def test_kora_image_field_chooses_another_image(client: Client, superuser: User) -> None:
    admin_class = type("A", (admin.ModelAdmin,), {"kora_image_field": "banner"})
    _, model_admin = _augmented(admin_class)
    brand = Brand(name="Acme", logo="brands/acme.png", banner="banners/acme.jpg")
    assert "/media/banners/acme.jpg" in getattr(model_admin, COLUMN)(brand)
    assert str(getattr(model_admin, COLUMN).short_description) == "Banner"


def test_admin_url_hook_gives_a_lighter_image() -> None:
    admin_class = type(
        "A", (admin.ModelAdmin,), {"kora_image_url": lambda self, obj: "/thumbs/acme.webp"}
    )
    _, model_admin = _augmented(admin_class)
    assert 'src="/thumbs/acme.webp"' in getattr(model_admin, COLUMN)(Brand(name="Acme"))


def test_models_without_image_get_no_column() -> None:
    site = admin.AdminSite(name="thumbnails_test")
    site.register(Customer)
    (result,) = AugmentationEngine(default_registry(), KoraSettings()).augment_site(site)
    assert "image_thumbnails" not in result.features


# ------------------------------------------------------------------ never override


@pytest.mark.parametrize(
    "attrs",
    [
        {"kora_image_field": None},
        {"kora_disabled_features": ("image_thumbnails",)},
        {"list_display": ("name", "logo")},
        {"get_list_display": lambda self, request: ("name",)},
    ],
)
def test_opt_out_and_customised_columns(attrs: dict[str, Any]) -> None:
    result, model_admin = _augmented(type("A", (admin.ModelAdmin,), attrs))
    assert "image_thumbnails" not in result.features
    assert COLUMN not in _list_display(model_admin)


def test_globally_disabled() -> None:
    settings = KoraSettings(disabled_features=frozenset({"image_thumbnails"}))
    result, _ = _augmented(settings=settings)
    assert "image_thumbnails" not in result.features


def test_developer_links_are_kept() -> None:
    _, model_admin = _augmented(type("A", (admin.ModelAdmin,), {"list_display_links": None}))
    request = RequestFactory().get("/")
    assert model_admin.get_list_display_links(request, _list_display(model_admin)) is None


def test_default_links_are_the_thumbnail_and_the_name() -> None:
    _, model_admin = _augmented()
    request = RequestFactory().get("/")
    links = model_admin.get_list_display_links(request, _list_display(model_admin))
    assert links == [COLUMN, "__str__"]
    assert model_admin.get_list_display_links(request, ["__str__"]) == ["__str__"]


# ------------------------------------------------------------------ exports and checks


def test_csv_export_writes_the_image_path(superuser: User) -> None:
    Brand.objects.create(name="Acme", logo="brands/acme.png")
    Brand.objects.create(name="Plain")
    model_admin = compat.get_registry(admin.site)[Brand]
    request = RequestFactory().get(CHANGELIST)
    request.user = superuser
    response = kora_export_csv(model_admin, request, Brand.objects.order_by("name"))
    assert isinstance(response, StreamingHttpResponse)
    content = b"".join(cast("Iterator[bytes]", response.streaming_content)).decode("utf-8")
    rows = list(csv.reader(io.StringIO(content[1:])))
    assert rows == [["Logo", "Brand"], ["brands/acme.png", "Acme"], ["", "Plain"]]


@pytest.mark.parametrize(("value", "valid"), [("banner", True), (None, True), ("name", False)])
def test_kora_image_field_check(value: str | None, valid: bool) -> None:
    admin_class = type("A", (admin.ModelAdmin,), {"kora_image_field": value})
    messages = model_admin_messages({Brand: admin_class(Brand, admin.AdminSite())})
    errors = [m for m in messages if m.id == "kora.E005"]
    assert (errors == []) is valid
    if errors:
        assert errors[0].level == checks.ERROR
        assert "'name' is not an ImageField of testapp.Brand" in errors[0].msg
