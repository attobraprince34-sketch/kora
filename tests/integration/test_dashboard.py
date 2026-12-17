"""The dashboard on the admin index and its widget endpoint."""

import datetime
import json
import re
from decimal import Decimal
from typing import Any

import pytest
from django.contrib import admin
from django.contrib.admin.models import ADDITION, CHANGE, DELETION, LogEntry
from django.contrib.auth.models import User
from django.contrib.contenttypes.models import ContentType
from django.db import connection
from django.test import Client, override_settings
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from kora import compat, ui
from kora.dashboard import payloads
from kora.dashboard.widgets import WidgetKind
from tests.conftest import grant
from tests.testapp.models import Category, Customer, Order, Product

pytestmark = pytest.mark.django_db

WIDGET = "/admin/kora/widget/{}/"


@pytest.fixture
def data() -> dict[str, Any]:
    now = timezone.now()
    ada = Customer.objects.create(
        first_name="Ada", last_name="L", email="ada@example.com", is_vip=True
    )
    bob = Customer.objects.create(first_name="Bob", last_name="M", email="bob@example.com")
    orders = [
        Order.objects.create(
            customer=ada, placed_at=now - datetime.timedelta(days=d), status=s, total=t
        )
        for d, s, t in [(0, "paid", 10), (1, "paid", 5), (2, "pending", 1), (12, "cancelled", 100)]
    ]
    Order.objects.create(customer=bob, placed_at=now, status="pending", total=2)
    category = Category.objects.create(name="Books", slug="books")
    Product.objects.create(name="Novel", sku="n1", category=category, price=3, status="published")
    return {"ada": ada, "bob": bob, "orders": orders}


def widget(client: Client, widget_id: str, **params: str) -> Any:
    response = client.get(WIDGET.format(widget_id), params)
    assert response.status_code == 200, response.content
    return response.json()


def widget_ids(html: str) -> list[str]:
    return re.findall(r'data-kora-widget="/admin/kora/widget/([^/"]+)/"', html)


def test_index_renders_skeletons_without_querying_models(
    client: Client, superuser: User, data: Any
) -> None:
    client.force_login(superuser)
    with CaptureQueriesContext(connection) as queries:
        html = client.get("/admin/").content.decode()
    assert not [q for q in queries.captured_queries if "testapp_" in q["sql"]]
    assert widget_ids(html) == [
        "kpi.testapp.customer",
        "kpi.testapp.order",
        "kpi.testapp.order.total",
        "kpi.testapp.product",
        "timeseries.testapp.customer",
        "distribution.testapp.customer.is_vip",
        "distribution.testapp.order.status",
        "top.testapp.order.customer",
        "activity",
    ]
    assert 'aria-busy="true"' in html
    assert 'id="kora-dashboard-strings"' in html
    assert 'data-kora-range="30" aria-pressed="true"' in html
    assert "recent-actions-module" not in html  # replaced by Kora's activity feed
    assert 'class="colM' in html


def test_dashboard_strings_are_json(client: Client, superuser: User) -> None:
    client.force_login(superuser)
    html = client.get("/admin/").content.decode()
    match = re.search(
        r'<script id="kora-dashboard-strings" type="application/json">(.*?)</script>', html
    )
    assert match
    assert json.loads(match.group(1))["retry"] == "Retry"


def test_user_only_sees_permitted_models(client: Client, staff_user: User, data: Any) -> None:
    client.force_login(grant(staff_user, "view_customer"))
    html = client.get("/admin/").content.decode()
    assert widget_ids(html) == [
        "kpi.testapp.customer",
        "timeseries.testapp.customer",
        "distribution.testapp.customer.is_vip",
        "activity",
    ]
    assert "Order" not in html
    for forbidden in [
        "kpi.testapp.order",
        "distribution.testapp.order.status",
        "top.testapp.order.customer",
    ]:
        assert client.get(WIDGET.format(forbidden)).status_code == 404
    assert widget(client, "kpi.testapp.customer")["data"]["value"] == 2


def test_top_list_needs_the_related_model_too(client: Client, staff_user: User, data: Any) -> None:
    client.force_login(grant(staff_user, "view_order"))
    assert "top.testapp.order.customer" not in widget_ids(client.get("/admin/").content.decode())
    assert client.get(WIDGET.format("top.testapp.order.customer")).status_code == 404


def test_staff_without_permissions_gets_the_stock_index(client: Client, staff_user: User) -> None:
    client.force_login(staff_user)
    html = client.get("/admin/").content.decode()
    assert "data-kora-dashboard" not in html
    assert client.get(WIDGET.format("activity")).status_code == 404


def test_anonymous_users_are_redirected_to_login(client: Client) -> None:
    response = client.get(WIDGET.format("activity"))
    assert response.status_code == 302
    assert "/admin/login/" in response["Location"]


@pytest.mark.parametrize(
    "query", [{"range": "14"}, {"range": "abc"}, {"range": "-7"}, {"range": "30", "x": "1"}]
)
def test_parameters_are_whitelisted(
    client: Client, superuser: User, query: dict[str, str]
) -> None:
    client.force_login(superuser)
    assert client.get(WIDGET.format("activity"), query).status_code == 400


@pytest.mark.parametrize(
    "widget_id",
    ["kpi.testapp.tag", "kpi.auth.nope", "KPI.testapp.order", "kpi.a.b.c.d.e", "kpi;drop"],
)
def test_unknown_widgets_are_not_found(client: Client, superuser: User, widget_id: str) -> None:
    client.force_login(superuser)
    assert client.get(WIDGET.format(widget_id)).status_code == 404


@override_settings(KORA={"dashboard": False})
def test_dashboard_can_be_disabled(client: Client, superuser: User) -> None:
    client.force_login(superuser)
    html = client.get("/admin/").content.decode()
    assert "data-kora-dashboard" not in html
    assert "recent-actions-module" in html
    assert 'id="kora-sidebar"' in html  # the theme stays
    assert client.get(WIDGET.format("activity")).status_code == 404


def test_dashboard_failure_gives_the_stock_index(
    client: Client,
    superuser: User,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    def explode(*args: object) -> None:
        raise RuntimeError("boom")

    monkeypatch.setattr(ui, "dashboard_view", explode)
    client.force_login(superuser)
    html = client.get("/admin/").content.decode()
    assert "data-kora-dashboard" not in html
    assert "recent-actions-module" in html
    assert caplog.text.count("could not build the dashboard") == 1  # computed once per page


def test_dashboard_is_only_computed_on_the_index(
    client: Client, superuser: User, monkeypatch: pytest.MonkeyPatch
) -> None:
    def explode(*args: object) -> None:
        raise AssertionError("the dashboard must not be built here")

    monkeypatch.setattr(ui, "dashboard_view", explode)
    client.force_login(superuser)
    assert client.get("/admin/testapp/customer/").status_code == 200


def test_widget_failure_is_a_json_error(
    client: Client,
    superuser: User,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    def explode(*args: object) -> None:
        raise RuntimeError("boom")

    monkeypatch.setitem(payloads._BUILDERS, WidgetKind.KPI, explode)
    client.force_login(superuser)
    response = client.get(WIDGET.format("kpi.testapp.customer"))
    assert response.status_code == 500
    assert response.json() == {"error": "This widget could not be loaded."}
    assert "kpi.testapp.customer" in caplog.text


def test_kpi_payload(client: Client, superuser: User, data: Any) -> None:
    client.force_login(superuser)
    payload = widget(client, "kpi.testapp.order", range="7")
    assert payload["kind"] == "kpi"
    assert payload["title"] == "Orders"
    kpi = payload["data"]
    assert kpi["value"] == 4  # OrderAdmin.get_queryset hides the cancelled order
    assert kpi["approximate"] is False
    assert kpi["url"] == "/admin/testapp/order/"
    assert len(kpi["dates"]) == len(kpi["series"]) == 7
    assert kpi["current"] == 4
    assert kpi["previous"] == 0
    assert kpi["change"] is None
    assert sum(kpi["series"]) == 4


def test_kpi_sum_payload(client: Client, superuser: User, data: Any) -> None:
    client.force_login(superuser)
    kpi = widget(client, "kpi.testapp.order.total", range="7")["data"]
    assert kpi["value"] == 18.0
    assert kpi["current"] == 18.0
    assert widget(client, "kpi.testapp.order.total", range="90")["data"]["value"] == 18.0


def test_kpi_variation(client: Client, superuser: User, data: Any) -> None:
    for days in [8, 9]:  # in the previous 7-day period
        old = Customer.objects.create(
            first_name="Old", last_name=str(days), email=f"old{days}@example.com"
        )
        created_at = timezone.now() - datetime.timedelta(days=days)
        Customer.objects.filter(pk=old.pk).update(created_at=created_at)  # bypass auto_now_add
    client.force_login(superuser)
    kpi = widget(client, "kpi.testapp.customer", range="7")["data"]
    assert (kpi["current"], kpi["previous"], kpi["change"]) == (2, 2, 0.0)


def test_kpi_uses_estimates_for_large_unfiltered_tables(
    client: Client, superuser: User, data: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(payloads, "estimate_rows", lambda model, using: 2_000_000)
    client.force_login(superuser)
    customers = widget(client, "kpi.testapp.customer")["data"]
    assert (customers["value"], customers["approximate"]) == (2_000_000, True)
    orders = widget(client, "kpi.testapp.order")["data"]  # filtered by get_queryset: exact
    assert (orders["value"], orders["approximate"]) == (4, False)


def test_timeseries_payload(client: Client, superuser: User, data: Any) -> None:
    client.force_login(superuser)
    payload = widget(client, "timeseries.testapp.customer", range="7")["data"]
    assert len(payload["dates"]) == 7
    assert [s["label"] for s in payload["series"]] == ["Customers", "Orders", "Products"]
    assert sum(payload["series"][1]["values"]) == 4


def test_distribution_payload(client: Client, superuser: User, data: Any) -> None:
    client.force_login(superuser)
    status = widget(client, "distribution.testapp.order.status", range="7")["data"]
    assert status["segments"] == [
        {"label": "Paid", "value": 2, "other": False},
        {"label": "Pending", "value": 2, "other": False},
    ]
    assert status["total"] == 4
    assert status["ranged"] is True
    vip = widget(client, "distribution.testapp.customer.is_vip")["data"]
    assert vip["segments"] == [
        {"label": "No", "value": 1, "other": False},
        {"label": "Yes", "value": 1, "other": False},
    ]


def test_small_groups_are_merged_into_other(
    client: Client, superuser: User, data: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(payloads, "DISTRIBUTION_SIZE", 1)
    client.force_login(superuser)
    segments = widget(client, "distribution.testapp.order.status")["data"]["segments"]
    assert segments == [
        {"label": "Paid", "value": 2, "other": False},
        {"label": "Other", "value": 2, "other": True},
    ]


def test_top_payload_skips_hidden_related_objects(
    client: Client, superuser: User, data: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    client.force_login(superuser)
    rows = widget(client, "top.testapp.order.customer")["data"]["rows"]
    assert rows == [
        {"label": "Ada L", "value": 3, "url": f"/admin/testapp/customer/{data['ada'].pk}/change/"},
        {"label": "Bob M", "value": 1, "url": f"/admin/testapp/customer/{data['bob'].pk}/change/"},
    ]
    customer_admin = compat.get_registry(admin.site)[Customer]
    hidden = Customer.objects.exclude(pk=data["ada"].pk)
    monkeypatch.setattr(customer_admin, "get_queryset", lambda request: hidden)
    rows = widget(client, "top.testapp.order.customer", range="90")["data"]["rows"]
    assert [row["label"] for row in rows] == ["Bob M"]


def _log(user: User, obj: Any, flag: int) -> LogEntry:
    return LogEntry.objects.create(
        user=user,
        content_type=ContentType.objects.get_for_model(obj),
        object_id=str(obj.pk),
        object_repr=str(obj),
        action_flag=flag,
        change_message=json.dumps([{"changed": {"fields": ["Status"]}}]) if flag == CHANGE else "",
    )


def test_activity_feed_rules(client: Client, superuser: User, staff_user: User, data: Any) -> None:
    staff = grant(staff_user, "view_customer")
    _log(superuser, data["ada"], ADDITION)
    _log(superuser, data["orders"][0], CHANGE)
    _log(staff, data["bob"], DELETION)
    client.force_login(superuser)
    entries = widget(client, "activity")["data"]["entries"]
    assert [(e["action"], e["object"]) for e in entries] == [
        ("deletion", "Bob M"),
        ("change", f"Order #{data['orders'][0].pk}"),
        ("addition", "Ada L"),
    ]
    assert entries[0]["url"] is None
    assert entries[1]["url"] == f"/admin/testapp/order/{data['orders'][0].pk}/change/"
    assert entries[1]["message"] == "Changed Status."
    assert entries[2]["user"] == "root"
    assert entries[2]["model"] == "Customer"
    client.force_login(staff)
    own = widget(client, "activity")["data"]["entries"]  # no admin.view_logentry: own actions only
    assert [e["object"] for e in own] == ["Bob M"]
    client.force_login(grant(staff, "view_logentry"))
    visible = widget(client, "activity")["data"]["entries"]  # never models the user cannot view
    assert [e["object"] for e in visible] == ["Bob M", "Ada L"]


def test_global_cache_is_shared_but_filtered_admins_are_per_user(
    client: Client, superuser: User, data: Any
) -> None:
    other = User.objects.create_superuser("root2", "root2@example.com", "password")
    client.force_login(superuser)
    assert widget(client, "kpi.testapp.customer")["data"]["value"] == 2
    assert widget(client, "kpi.testapp.order")["data"]["value"] == 4
    Customer.objects.create(first_name="New", last_name="C", email="new@example.com")
    Order.objects.create(customer=data["bob"], placed_at=timezone.now(), total=Decimal(1))
    client.force_login(other)
    assert widget(client, "kpi.testapp.customer")["data"]["value"] == 2  # global scope: cached
    assert widget(client, "kpi.testapp.order")["data"]["value"] == 5  # per-user scope
    client.force_login(superuser)
    assert widget(client, "kpi.testapp.order")["data"]["value"] == 4  # still cached for this user


@override_settings(KORA={"dashboard_cache_ttl": 0})
def test_cache_can_be_disabled(client: Client, superuser: User, data: Any) -> None:
    client.force_login(superuser)
    assert widget(client, "kpi.testapp.customer")["data"]["value"] == 2
    Customer.objects.create(first_name="New", last_name="C", email="new@example.com")
    assert widget(client, "kpi.testapp.customer")["data"]["value"] == 3
