"""Kora Doctor: each rule, the change list probe, the page and the command."""

from __future__ import annotations

import io
import json
import logging
from datetime import datetime, timezone
from decimal import Decimal
from typing import TYPE_CHECKING, Any

import pytest
from django.contrib import admin
from django.core.management import CommandError, call_command
from django.test import RequestFactory, override_settings

from kora.conf import KoraSettings
from kora.doctor import Severity, diagnose, diagnose_admin, rules
from kora.doctor.probe import probe, relation_paths
from kora.doctor.rules import Subject
from tests.testapp.models import (
    Category,
    Customer,
    Order,
    OrderLine,
    Product,
    Shipment,
)

if TYPE_CHECKING:
    from django.contrib.auth.models import User
    from django.db.models import Model
    from django.http import HttpRequest
    from django.test import Client

SETTINGS = KoraSettings()


def _subject(
    model: type[Model],
    rows: int,
    *,
    vendor: str = "sqlite",
    related_rows: int = 0,
    **options: Any,
) -> Subject:
    admin_class = type("ThingAdmin", (admin.ModelAdmin,), options)
    return Subject(
        model=model,
        model_admin=admin_class(model, admin.AdminSite()),
        rows=rows,
        vendor=vendor,
        settings=SETTINGS,
        count_rows=lambda _model: related_rows,
    )


def _codes(findings: list[Any]) -> list[tuple[str, Severity]]:
    return [(finding.code, finding.severity) for finding in findings]


# --- Static rules -----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("rows", "expected"),
    [
        (50, []),
        (5_000, [("KD101", Severity.INFO)]),
        (20_000, [("KD101", Severity.WARNING)]),
        (200_000, [("KD101", Severity.CRITICAL)]),
    ],
)
def test_unindexed_filter_severity_follows_the_table_size(
    rows: int, expected: list[tuple[str, Severity]]
) -> None:
    subject = _subject(Order, rows, list_filter=("status", "customer"))
    assert _codes(rules.unindexed_filters(subject)) == expected


def test_unindexed_filter_fix_and_ignored_entries() -> None:
    class Custom(admin.SimpleListFilter):
        title = parameter_name = "x"

    subject = _subject(
        Customer,
        50_000,
        list_filter=("is_vip", ("last_name", admin.AllValuesFieldListFilter), Custom),
        date_hierarchy="created_at",
    )
    findings = rules.unindexed_filters(subject)
    assert [f.title for f in findings] == [
        "Filter on last_name has no index",
        "Filter on created_at has no index",
    ]  # booleans and SimpleListFilter classes are skipped
    assert 'models.Index(fields=["last_name"])' in findings[0].fix
    assert findings[0].fix.startswith("# tests/testapp/models.py\nclass Customer(models.Model):")


def test_filter_across_a_relation_indexes_the_related_model() -> None:
    (finding,) = rules.unindexed_filters(
        _subject(Order, 50_000, list_filter=("customer__last_name",))
    )
    assert "class Customer(models.Model)" in finding.fix


def test_unindexed_ordering() -> None:
    assert _codes(rules.unindexed_ordering(_subject(Order, 50_000, ordering=("-placed_at",)))) == [
        ("KD102", Severity.WARNING)
    ]
    assert rules.unindexed_ordering(_subject(Order, 50_000, ordering=("-pk", "?"))) == []
    assert rules.unindexed_ordering(_subject(Category, 50_000)) == []


def test_substring_search_on_postgresql_suggests_a_trigram_index() -> None:
    subject = _subject(
        Customer,
        500_000,
        vendor="postgresql",
        search_fields=("first_name", "^last_name", "=email", "orders__status"),
    )
    (finding,) = rules.substring_search(subject)
    assert finding.code == "KD201"
    assert "first_name, orders__status" in finding.detail
    assert 'GinIndex(name="customer_first_name_trgm", fields=["first_name"]' in finding.fix
    assert "orders__status" not in finding.fix  # only own columns get an index


def test_substring_search_elsewhere_suggests_prefix_lookups() -> None:
    (finding,) = rules.substring_search(_subject(Customer, 500_000, search_fields=("first_name",)))
    assert 'search_fields = ["^first_name"]' in finding.fix
    assert "class ThingAdmin(admin.ModelAdmin):" in finding.fix
    assert rules.substring_search(_subject(Customer, 500, search_fields=("first_name",))) == []
    assert rules.substring_search(_subject(Customer, 500_000, search_fields=("=email",))) == []


def test_not_searchable() -> None:
    (small,) = rules.not_searchable(_subject(Customer, 10))
    assert small.severity is Severity.INFO
    assert 'search_fields = ["email", "first_name", "last_name"]' in small.fix
    (large,) = rules.not_searchable(_subject(Order, 10_000))
    assert large.severity is Severity.WARNING
    assert 'search_fields = ["=id"]' in large.fix
    assert rules.not_searchable(_subject(Customer, 10, search_fields=("email",))) == []


@pytest.mark.parametrize(
    ("related_rows", "expected"),
    [(10, []), (600, [Severity.WARNING]), (200_000, [Severity.CRITICAL])],
)
def test_relation_filter_over_a_large_table(related_rows: int, expected: list[Severity]) -> None:
    subject = _subject(
        Order, 10, related_rows=related_rows, list_filter=("customer", "status", "nope__x")
    )
    findings = rules.large_relation_filters(subject)
    assert [f.severity for f in findings] == expected
    if findings:
        assert '("customer", admin.RelatedOnlyFieldListFilter)' in findings[0].fix


# --- Probe: queries per row -------------------------------------------------------------


@pytest.fixture
def orders(db: None) -> list[Order]:
    category = Category.objects.create(name="Books", slug="books")
    product = Product.objects.create(name="Atlas", sku="A1", category=category, price=Decimal(9))
    placed = datetime(2026, 1, 1, tzinfo=timezone.utc)
    result = []
    for index in range(3):
        customer = Customer.objects.create(
            first_name=f"C{index}", last_name="X", email=f"c{index}@example.com"
        )
        order = Order.objects.create(customer=customer, placed_at=placed, total=Decimal(10))
        OrderLine.objects.create(order=order, product=product, unit_price=Decimal(9))
        result.append(order)
    return result


@pytest.fixture
def request_(superuser: User) -> HttpRequest:
    request = RequestFactory().get("/admin/")
    request.user = superuser
    return request


def customer_email(obj: Order) -> str:
    return obj.customer.email


def line_count(obj: Customer) -> int:
    return sum(order.lines.count() for order in obj.orders.all())


@pytest.mark.usefixtures("orders")
def test_probe_finds_a_column_that_queries_for_every_row(request_: HttpRequest) -> None:
    class OrderProbe(admin.ModelAdmin):
        list_display = ("id", "email")

        @admin.display()
        def email(self, obj: Order) -> str:
            return customer_email(obj)

    measured = probe(OrderProbe(Order, admin.AdminSite()), request_)
    assert measured.columns["id"].queries == 0
    cost = measured.columns["email"]
    assert (cost.queries, cost.rows, cost.models) == (3, 3, (Customer,))
    subject = _subject(Order, 3)
    (finding,) = rules.probed_columns(subject, measured)
    assert (finding.code, finding.severity) == ("KD301", Severity.WARNING)
    assert 'list_select_related = ["customer"]' in finding.fix


@pytest.mark.usefixtures("orders")
def test_probe_suggests_prefetching_reverse_relations(request_: HttpRequest) -> None:
    class CustomerProbe(admin.ModelAdmin):
        list_display = ("email", "lines")

        @admin.display()
        def lines(self, obj: Customer) -> int:
            return line_count(obj)

    measured = probe(CustomerProbe(Customer, admin.AdminSite()), request_)
    (finding,) = rules.probed_columns(_subject(Customer, 3), measured)
    assert finding.severity is Severity.WARNING
    assert "prefetch_related('orders')" in finding.fix
    assert Order in measured.columns["lines"].models


@pytest.mark.usefixtures("orders")
def test_probe_measures_str_and_keeps_existing_joins(
    request_: HttpRequest, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(OrderLine, "__str__", lambda self: f"{self.product} for {self.order}")

    class LineProbe(admin.ModelAdmin):
        list_display = ("__str__", "quantity")
        list_select_related = ("order",)

    measured = probe(LineProbe(OrderLine, admin.AdminSite()), request_)
    assert measured.select_related == ("order",)
    assert measured.text.queries == 3  # product only: order is joined
    (finding,) = rules.probed_text(_subject(OrderLine, 3), measured)
    assert finding.code == "KD302"
    assert 'list_select_related = ["order", "product"]' in finding.fix


@pytest.mark.usefixtures("orders")
def test_probe_rolls_back_and_survives_broken_columns(request_: HttpRequest) -> None:
    class Destructive(admin.ModelAdmin):
        list_display = ("id", "wipe", "broken")

        @admin.display()
        def wipe(self, obj: Order) -> str:
            Order.objects.filter(pk=obj.pk).delete()
            return ""

        @admin.display()
        def broken(self, obj: Order) -> str:
            raise ValueError

    measured = probe(Destructive(Order, admin.AdminSite()), request_)
    assert Order.objects.count() == 3
    assert measured.columns["broken"].queries == 0
    assert rules.probed_text(_subject(Order, 3), measured) == []


def test_relation_paths() -> None:
    assert relation_paths(OrderLine, (Customer, Product, OrderLine, Category)) == {
        "select_related": ["order__customer", "product", "product__category"]
    }
    assert relation_paths(Customer, (Order, Shipment)) == {"prefetch_related": ["orders"]}


# --- Runner -----------------------------------------------------------------------------


def _site(**admins: type[admin.ModelAdmin[Any]]) -> admin.AdminSite:
    site = admin.AdminSite(name="doctor_test")
    for label, admin_class in admins.items():
        site.register(
            {"order": Order, "customer": Customer, "category": Category}[label], admin_class
        )
    return site


@pytest.mark.usefixtures("orders")
def test_diagnose_examines_every_admin_worst_first(request_: HttpRequest) -> None:
    site = _site(
        order=type("A", (admin.ModelAdmin,), {"list_display": ("id", "customer_email")}),
        category=type("B", (admin.ModelAdmin,), {"search_fields": ("name",)}),
    )
    site._registry[Order].customer_email = customer_email  # type: ignore[attr-defined]
    report = diagnose(site, SETTINGS, request_)
    assert report.probed
    assert [a.label for a in report.admins] == ["testapp.Order", "testapp.Category"]
    assert {f.code for f in report.admins[0].findings} == {"KD301", "KD401"}
    assert report.admins[1].findings == ()
    assert [a.label for a in diagnose(site, SETTINGS, labels=["TESTAPP.category"]).admins] == [
        "testapp.Category"
    ]
    assert not diagnose(site, SETTINGS).probed


@pytest.mark.django_db
def test_a_failing_rule_is_logged_and_skipped(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture, request_: HttpRequest
) -> None:
    def explode(*args: object) -> list[Any]:
        raise RuntimeError

    monkeypatch.setattr(rules, "STATIC_RULES", (explode, rules.not_searchable))
    monkeypatch.setattr("kora.doctor.runner.STATIC_RULES", (explode, rules.not_searchable))
    monkeypatch.setattr("kora.doctor.runner.PROBED_RULES", (explode,))
    with caplog.at_level(logging.ERROR, logger="kora"):
        report = diagnose_admin(
            Customer, admin.ModelAdmin(Customer, admin.AdminSite()), SETTINGS, request_
        )
    assert [f.code for f in report.findings] == ["KD401"]
    assert "explode failed" in caplog.text


@pytest.mark.django_db
def test_a_failing_probe_is_logged(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture, request_: HttpRequest
) -> None:
    monkeypatch.setattr("kora.doctor.runner.probe", lambda *args: 1 / 0)
    with caplog.at_level(logging.ERROR, logger="kora"):
        diagnose_admin(Customer, admin.ModelAdmin(Customer, admin.AdminSite()), SETTINGS, request_)
    assert "could not read the change list" in caplog.text


# --- Page -------------------------------------------------------------------------------

URL = "/admin/kora/doctor/"


def test_page_for_superusers(client: Client, superuser: User) -> None:
    client.force_login(superuser)
    response = client.get(URL)
    assert response.status_code == 200
    html = response.content.decode()
    assert "Kora Doctor" in html
    assert 'data-kora-copy="kora-fix-' in html
    assert f'href="{URL}"' in client.get("/admin/").content.decode()  # user menu link


def test_page_is_refused_to_other_staff(client: Client, staff_user: User) -> None:
    client.force_login(staff_user)
    assert client.get(URL).status_code == 403
    assert URL not in client.get("/admin/").content.decode()


def test_page_requires_login_and_no_parameters(client: Client, superuser: User) -> None:
    assert client.get(URL).status_code == 302
    client.force_login(superuser)
    assert client.get(URL, {"x": "1"}).status_code == 400


def test_page_can_be_disabled(client: Client, superuser: User) -> None:
    client.force_login(superuser)
    with override_settings(KORA={"doctor": False}):
        assert client.get(URL).status_code == 404
        assert URL not in client.get("/admin/").content.decode()


# --- Command ----------------------------------------------------------------------------


def _run(*args: str) -> str:
    out = io.StringIO()
    call_command("kora_doctor", *args, "--no-color", stdout=out)
    return out.getvalue()


@pytest.mark.django_db
def test_command_text_and_filters() -> None:
    text = _run("testapp.Product")
    assert text.startswith("Kora Doctor  ")
    assert "testapp.Product" in text
    assert "KD401 Not searchable" in text
    assert "testapp.Order" not in text
    assert "Row checks skipped" in text  # no superuser in the database


@pytest.mark.usefixtures("superuser")
def test_command_json_and_probe() -> None:
    data = json.loads(_run("--format", "json", "testapp.Category"))
    assert data["probed"] is True
    assert data["admins"][0]["model"] == "testapp.Category"
    assert "Row checks skipped" in _run("--no-probe", "testapp.Category")


@pytest.mark.django_db
def test_command_fail_on() -> None:
    _run("--fail-on", "critical", "testapp.Product")
    with pytest.raises(CommandError, match="at or above"):
        _run("--fail-on", "info", "testapp.Product")


def test_command_user_option(staff_user: User) -> None:
    assert "Row checks skipped" not in _run("--user", staff_user.username, "testapp.Category")
    with pytest.raises(CommandError, match="No user named"):
        _run("--user", "nobody")
