"""The command palette: navigation data, object search endpoint and permissions."""

import json
import re
from typing import Any

import pytest
from django.contrib import admin
from django.contrib.auth.models import User
from django.test import Client, override_settings

from kora import compat
from kora.search import global_search
from tests.conftest import grant
from tests.testapp.models import Category, Customer, Product

pytestmark = pytest.mark.django_db

URL = "/admin/kora/search/"


@pytest.fixture
def people() -> dict[str, Customer]:
    return {
        name: Customer.objects.create(
            first_name=name, last_name="Lovelace", email=f"{name}@example.com"
        )
        for name in ["Ada", "Adaline", "Bob"]
    }


def search(client: Client, term: str) -> Any:
    response = client.get(URL, {"q": term})
    assert response.status_code == 200, response.content
    return response.json()


def labels(payload: Any) -> list[str]:
    return [hit["label"] for hit in payload["results"]]


def test_only_admins_with_search_fields_are_searched(
    client: Client, superuser: User, people: Any
) -> None:
    category = Category.objects.create(name="Ada books", slug="ada")
    Product.objects.create(
        name="Ada product", sku="ada", category=category, price=1
    )  # no search_fields
    client.force_login(superuser)
    payload = search(client, "ada")
    assert labels(payload) == ["Ada books", "Adaline Lovelace", "Ada Lovelace"]
    assert payload["results"][0] == {
        "label": "Ada books",
        "model": "Category",
        "url": f"/admin/testapp/category/{category.pk}/change/",
    }
    assert payload["truncated"] is False


def test_user_only_finds_models_they_can_view(
    client: Client, staff_user: User, people: Any
) -> None:
    Category.objects.create(name="Ada books", slug="ada")
    client.force_login(grant(staff_user, "view_customer"))
    assert labels(search(client, "ada")) == ["Adaline Lovelace", "Ada Lovelace"]
    client.force_login(User.objects.create_user("nobody", is_staff=True))
    assert search(client, "ada")["results"] == []


def test_row_level_filtering_and_object_permissions_apply(
    client: Client, superuser: User, people: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    customer_admin = compat.get_registry(admin.site)[Customer]
    monkeypatch.setattr(
        customer_admin, "get_queryset", lambda request: Customer.objects.exclude(first_name="Ada")
    )
    client.force_login(superuser)
    assert labels(search(client, "ada")) == ["Adaline Lovelace"]
    monkeypatch.setattr(
        customer_admin, "has_view_permission", lambda request, obj=None: obj is None
    )
    assert labels(search(client, "ada")) == []


def test_results_are_capped(
    client: Client, superuser: User, people: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    client.force_login(superuser)
    monkeypatch.setattr(global_search, "PER_MODEL", 1)
    payload = search(client, "lovelace")
    assert labels(payload) == ["Bob Lovelace"]
    assert payload["truncated"] is True
    monkeypatch.setattr(global_search, "PER_MODEL", 5)
    monkeypatch.setattr(global_search, "MAX_RESULTS", 2)
    payload = search(client, "lovelace")
    assert len(payload["results"]) == 2
    assert payload["truncated"] is True


def test_number_of_searched_models_is_capped(
    client: Client, superuser: User, people: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    Category.objects.create(name="Ada books", slug="ada")
    monkeypatch.setattr(global_search, "MAX_MODELS", 3)
    client.force_login(superuser)
    payload = search(client, "ada")
    assert labels(payload) == [
        "Ada books"
    ]  # auth.group, auth.user, testapp.category: customers are left out
    assert payload["truncated"] is True


def test_duplicates_are_removed(
    client: Client, superuser: User, people: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    customer_admin = compat.get_registry(admin.site)[Customer]
    joined = Customer.objects.filter(first_name="Ada").union(Customer.objects.none(), all=True)

    def duplicates(request: Any, queryset: Any, term: str) -> Any:
        return queryset.filter(pk__in=joined.values("pk")), True

    monkeypatch.setattr(customer_admin, "get_search_results", duplicates)
    client.force_login(superuser)
    assert labels(search(client, "ada")) == ["Ada Lovelace"]


def test_a_broken_admin_does_not_break_the_search(
    client: Client,
    superuser: User,
    people: Any,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    Category.objects.create(name="Ada books", slug="ada")

    def explode(request: Any, queryset: Any, term: str) -> Any:
        raise RuntimeError("boom")

    monkeypatch.setattr(compat.get_registry(admin.site)[Category], "get_search_results", explode)
    client.force_login(superuser)
    assert labels(search(client, "ada")) == ["Adaline Lovelace", "Ada Lovelace"]
    assert "could not search testapp.Category" in caplog.text


@pytest.mark.parametrize(
    "query", [{"q": "a"}, {"q": " a "}, {"q": "x" * 101}, {}, {"q": "ada", "page": "2"}]
)
def test_parameters_are_validated(client: Client, superuser: User, query: dict[str, str]) -> None:
    client.force_login(superuser)
    assert client.get(URL, query).status_code == 400


def test_anonymous_users_are_redirected(client: Client) -> None:
    response = client.get(URL, {"q": "ada"})
    assert response.status_code == 302
    assert "/admin/login/" in response["Location"]


def _palette_data(html: str) -> Any:
    match = re.search(
        r'<script id="kora-palette-data" type="application/json">(.*?)</script>', html
    )
    return json.loads(match.group(1)) if match else None


def test_palette_markup_and_navigation_items(client: Client, staff_user: User) -> None:
    client.force_login(grant(staff_user, "view_customer", "add_category", "view_category"))
    html = client.get("/admin/testapp/customer/").content.decode()
    assert "data-kora-palette-open" in html
    assert 'role="combobox"' in html
    data = _palette_data(html)
    assert data["searchUrl"] == URL
    assert data["items"] == [
        {"label": "Home", "group": "", "url": "/admin/"},
        {"label": "Categories", "group": "Testapp", "url": "/admin/testapp/category/"},
        {"label": "Add category", "group": "Testapp", "url": "/admin/testapp/category/add/"},
        {"label": "Customers", "group": "Testapp", "url": "/admin/testapp/customer/"},
    ]
    assert data["strings"]["noResults"] == "No results."


def test_no_palette_on_the_login_page(client: Client) -> None:
    html = client.get("/admin/login/").content.decode()
    assert "data-kora-palette" not in html
    assert _palette_data(html) is None


@override_settings(KORA={"command_palette": False})
def test_palette_can_be_disabled(client: Client, superuser: User) -> None:
    client.force_login(superuser)
    html = client.get("/admin/").content.decode()
    assert "data-kora-palette" not in html
    assert client.get(URL, {"q": "ada"}).status_code == 404
