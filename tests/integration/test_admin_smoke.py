import pytest
from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import Client


def test_project_checks_are_clean() -> None:
    call_command("check", fail_level="WARNING")


@pytest.mark.django_db
def test_no_missing_migrations() -> None:
    call_command("makemigrations", "--check", "--dry-run", verbosity=0)


@pytest.mark.django_db
def test_login_page_renders(client: Client) -> None:
    assert client.get("/admin/login/").status_code == 200


def test_admin_index_renders_for_superuser(client: Client, superuser: User) -> None:
    client.force_login(superuser)
    response = client.get("/admin/")
    assert response.status_code == 200
    assert b"Customers" in response.content


@pytest.mark.parametrize(
    "url", ["/admin/testapp/order/", "/admin/testapp/product/add/", "/admin/auth/user/"]
)
def test_admin_pages_render(client: Client, superuser: User, url: str) -> None:
    client.force_login(superuser)
    assert client.get(url).status_code == 200
