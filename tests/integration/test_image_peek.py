"""The object's image in the quick look (ADR 0019)."""

from typing import Any

import pytest
from django.contrib import admin
from django.contrib.auth.models import User
from django.test import Client, RequestFactory

from kora.objects import peek
from tests.conftest import grant
from tests.testapp.models import Brand, Customer

pytestmark = pytest.mark.django_db

PEEK = "/admin/kora/peek/"


def _peek(client: Client, user: User, obj: Any) -> Any:
    client.force_login(user)
    response = client.get(PEEK, {"model": obj._meta.label_lower, "id": str(obj.pk)})
    assert response.status_code == 200
    return response.json()


def _admin(**attrs: Any) -> Any:
    return type("A", (admin.ModelAdmin,), attrs)(Brand, admin.site)


def _image(model_admin: Any, obj: Any, user: User) -> str | None:
    request = RequestFactory().get("/")
    request.user = user
    return peek(request, admin.site, model_admin, obj).image


def test_peek_returns_the_image(client: Client, superuser: User) -> None:
    acme = Brand.objects.create(name="Acme", logo="brands/acme.png")
    data = _peek(client, superuser, acme)
    assert data["image"] == "/media/brands/acme.png"
    assert {"label": "Logo", "value": "brands/acme.png"} in data["fields"]


def test_no_image_is_null(client: Client, superuser: User) -> None:
    assert _peek(client, superuser, Brand.objects.create(name="Plain"))["image"] is None
    customer = Customer.objects.create(first_name="A", last_name="B", email="a@example.com")
    assert _peek(client, superuser, customer)["image"] is None


def test_permission_is_checked_before_anything(client: Client, staff_user: User) -> None:
    acme = Brand.objects.create(name="Acme", logo="brands/acme.png")
    client.force_login(staff_user)
    response = client.get(PEEK, {"model": "testapp.brand", "id": str(acme.pk)})
    assert response.status_code in {403, 404}
    assert b"acme.png" not in response.content
    assert _peek(client, grant(staff_user, "view_brand"), acme)["image"] == (
        "/media/brands/acme.png"
    )


def test_chosen_field_and_opt_out(superuser: User) -> None:
    brand = Brand.objects.create(name="Acme", logo="brands/a.png", banner="banners/a.jpg")
    assert _image(_admin(kora_image_field="banner"), brand, superuser) == "/media/banners/a.jpg"
    assert _image(_admin(kora_image_field=None), brand, superuser) is None


def test_image_hidden_from_the_form_stays_hidden(superuser: User) -> None:
    brand = Brand.objects.create(name="Acme", logo="brands/a.png")
    assert _image(_admin(fields=["name"]), brand, superuser) is None
    assert _image(_admin(exclude=["logo"]), brand, superuser) is None


def test_admin_hook_shows_an_image_even_without_the_field(superuser: User) -> None:
    def kora_image_url(self: Any, obj: Brand) -> str:
        return "/thumbs/a.webp"

    model_admin = _admin(fields=["name"], kora_image_url=kora_image_url)
    assert _image(model_admin, Brand.objects.create(name="Acme"), superuser) == "/thumbs/a.webp"


def test_unsafe_url_is_not_sent(superuser: User) -> None:
    model_admin = _admin(kora_image_url=lambda self, obj: "javascript:alert(1)")
    assert _image(model_admin, Brand.objects.create(name="Acme"), superuser) is None
