"""Custom widgets on the dashboard and its layout key (the layout lives in the browser)."""

import re
from collections.abc import Iterator

import pytest
from django.contrib.auth.models import User
from django.http import HttpRequest
from django.test import Client, override_settings

from kora.dashboard import DistributionWidget, KpiWidget, ListWidget, Period, Row, custom, register
from tests.conftest import grant
from tests.testapp.models import Customer

pytestmark = pytest.mark.django_db

WIDGET = "/admin/kora/widget/{}/"
calls: list[str] = []


class Customers(KpiWidget):
    title = "Customers today"
    models = ("testapp.Customer",)
    uses_range = False

    def get_value(self, request: HttpRequest, period: Period) -> int:
        calls.append("customers")
        return Customer.objects.count()


class Domains(DistributionWidget):
    title = "E-mail domains"
    models = ("testapp.Customer",)
    cache_timeout = 0

    def get_segments(self, request: HttpRequest, period: Period) -> list[tuple[str, int]]:
        calls.append(f"domains {period.days}")
        return [("example.com", Customer.objects.count())]


class Admins(ListWidget):
    title = "Staff"

    def get_rows(self, request: HttpRequest, period: Period) -> Iterator[Row]:
        for user in User.objects.order_by("username"):
            yield Row(user.username, 1)


class Broken(ListWidget):
    title = "Broken"
    models = ("testapp.Customer",)

    def get_rows(self, request: HttpRequest, period: Period) -> Iterator[Row]:
        raise RuntimeError


@pytest.fixture(autouse=True)
def widgets(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(custom, "_registry", {})
    calls.clear()
    for widget in (Customers, Domains, Admins, Broken):
        register(widget)
    Customer.objects.create(first_name="Ada", last_name="L", email="ada@example.com")


def ids(html: str) -> list[str]:
    return re.findall(r'data-kora-widget-id="([^"]+)"', html)


def test_superusers_see_every_widget_in_place(client: Client, superuser: User) -> None:
    client.force_login(superuser)
    html = client.get("/admin/").content.decode()
    found = ids(html)
    assert found.index("custom.customers") < found.index("timeseries.testapp.customer")
    grid = ["custom.domains", "custom.admins", "custom.broken", "activity"]
    assert found[-4:] == grid
    assert (
        f'data-kora-widget="{WIDGET.format("custom.customers")}" '
        'data-kora-widget-id="custom.customers" data-kora-ranged="false"'
    ) in html
    assert f'data-kora-layout-key="kora.layout.admin.{superuser.pk}"' in html


def test_widgets_follow_model_permissions(client: Client, staff_user: User) -> None:
    client.force_login(grant(staff_user, "view_order"))
    html = client.get("/admin/").content.decode()
    assert not [i for i in ids(html) if i.startswith("custom.")]
    for widget_id in ("custom.customers", "custom.admins"):
        assert client.get(WIDGET.format(widget_id)).status_code == 404

    client.force_login(grant(staff_user, "view_customer"))
    found = ids(client.get("/admin/").content.decode())
    assert {"custom.customers", "custom.domains", "custom.broken"} <= set(found)
    assert "custom.admins" not in found


def test_payloads_and_caching(client: Client, superuser: User) -> None:
    client.force_login(superuser)
    for _ in range(2):
        data = client.get(WIDGET.format("custom.customers")).json()
        assert data["kind"] == "kpi"
        assert data["data"]["value"] == 1
    assert calls == ["customers"]  # cached with the default timeout

    for days in ("7", "7", "30"):
        data = client.get(WIDGET.format("custom.domains"), {"range": days}).json()
        assert data["data"]["segments"][0]["label"] == "example.com"
    assert calls[1:] == ["domains 7", "domains 7", "domains 30"]  # cache_timeout = 0

    rows = client.get(WIDGET.format("custom.admins")).json()["data"]["rows"]
    assert rows == [{"label": "root", "value": 1, "url": None}]


def test_the_cache_is_per_user(client: Client, superuser: User, staff_user: User) -> None:
    client.force_login(superuser)
    client.get(WIDGET.format("custom.customers"))
    client.force_login(grant(staff_user, "view_customer"))
    client.get(WIDGET.format("custom.customers"))
    assert calls == ["customers", "customers"]


def test_a_failing_widget_is_a_json_error(
    client: Client, superuser: User, caplog: pytest.LogCaptureFixture
) -> None:
    client.force_login(superuser)
    response = client.get(WIDGET.format("custom.broken"))
    assert response.status_code == 500
    assert response.json() == {"error": "This widget could not be loaded."}
    assert "could not compute dashboard widget custom.broken" in caplog.text


def test_unregistered_widgets_are_not_found(client: Client, superuser: User) -> None:
    client.force_login(superuser)
    assert client.get(WIDGET.format("custom.nothing")).status_code == 404


@override_settings(KORA={"customize_dashboard": False})
def test_the_setting_turns_customisation_off(client: Client, superuser: User) -> None:
    client.force_login(superuser)
    html = client.get("/admin/").content.decode()
    assert "data-kora-layout-key" not in html
    assert "custom.customers" in ids(html)
