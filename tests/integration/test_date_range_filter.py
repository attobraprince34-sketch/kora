"""Date filters with a "from ... to ..." form (kora.filters and the date_range_filter feature)."""

import datetime
import logging
from typing import Any

import pytest
from django.contrib import admin
from django.contrib.admin.filters import (
    AllValuesFieldListFilter,
    DateFieldListFilter,
    FieldListFilter,
)
from django.contrib.admin.options import IncorrectLookupParameters
from django.contrib.auth.models import User
from django.db import models
from django.test import Client, RequestFactory, override_settings

from kora import compat
from kora.augment.base import AugmentContext
from kora.augment.features.date_range_filter import (
    DateRangeFilterFeature,
    DateRangeFilterMixin,
    upgrade_entry,
)
from kora.conf import KoraSettings
from kora.filters import DateRangeListFilter
from kora.introspection import get_profile
from tests.testapp.admin import ShipmentAdmin
from tests.testapp.models import Category, Customer, Order, Product

UTC = datetime.timezone.utc

pytestmark = pytest.mark.django_db


class OrderDates(DateRangeFilterMixin, admin.ModelAdmin):
    list_filter = ("placed_at", "status")


class ProductDates(DateRangeFilterMixin, admin.ModelAdmin):
    list_filter = ("released_on",)


@pytest.fixture
def orders() -> dict[str, Order]:
    customer = Customer.objects.create(first_name="Ada", last_name="L", email="ada@example.com")
    days = {
        "nov30": datetime.datetime(2026, 11, 30, 23, 0, tzinfo=UTC),
        "dec01": datetime.datetime(2026, 12, 1, 0, 0, tzinfo=UTC),
        "dec10": datetime.datetime(2026, 12, 10, 23, 59, tzinfo=UTC),
        "dec11": datetime.datetime(2026, 12, 11, 0, 0, tzinfo=UTC),
    }
    return {
        name: Order.objects.create(customer=customer, placed_at=when)
        for name, when in days.items()
    }


def _changelist(model_admin: admin.ModelAdmin, user: User, query: str) -> Any:
    request = RequestFactory().get(f"/admin/x/?{query}")
    request.user = user
    return model_admin.get_changelist_instance(request)


def _names(user: User, query: str, orders: dict[str, Order]) -> set[str]:
    changelist = _changelist(OrderDates(Order, admin.site), user, query)
    names = {order.pk: name for name, order in orders.items()}
    return {names[pk] for pk in changelist.queryset.values_list("pk", flat=True)}


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("", {"nov30", "dec01", "dec10", "dec11"}),
        ("placed_at__gte=2026-12-01&placed_at__to=2026-12-10", {"dec01", "dec10"}),
        ("placed_at__gte=2026-12-01", {"dec01", "dec10", "dec11"}),
        ("placed_at__to=2026-11-30", {"nov30"}),
        ("placed_at__gte=&placed_at__to=", {"nov30", "dec01", "dec10", "dec11"}),
        # Django's own links (and bookmarks) keep working.
        (
            "placed_at__gte=2026-12-01+00:00:00%2B00:00&placed_at__lt=2026-12-11+00:00:00%2B00:00",
            {"dec01", "dec10"},
        ),
    ],
)
def test_datetime_ranges_include_the_last_day(
    superuser: User, orders: dict[str, Order], query: str, expected: set[str]
) -> None:
    assert _names(superuser, query, orders) == expected


@override_settings(TIME_ZONE="Asia/Tokyo")
def test_days_are_read_in_the_current_time_zone(superuser: User, orders: dict[str, Order]) -> None:
    # 2026-12-01 in Tokyo runs from 2026-11-30 15:00 to 2026-12-01 15:00 UTC.
    query = "placed_at__gte=2026-12-01&placed_at__to=2026-12-01"
    assert _names(superuser, query, orders) == {"nov30", "dec01"}


@override_settings(USE_TZ=False)
def test_naive_datetimes_without_time_zone_support(superuser: User) -> None:
    customer = Customer.objects.create(first_name="Ada", last_name="L", email="ada@example.com")
    Order.objects.create(customer=customer, placed_at=datetime.datetime(2026, 12, 5, 12, 0))
    changelist = _changelist(OrderDates(Order, admin.site), superuser, "placed_at__to=2026-12-05")
    assert changelist.queryset.count() == 1


def test_date_fields_and_null_dates(superuser: User) -> None:
    category = Category.objects.create(name="C", slug="c")
    for sku, day in (
        ("a", datetime.date(2026, 3, 1)),
        ("b", datetime.date(2026, 3, 31)),
        ("c", None),
    ):
        Product.objects.create(name=sku, sku=sku, category=category, price=1, released_on=day)
    model_admin = ProductDates(Product, admin.site)

    def skus(query: str) -> set[str]:
        changelist = _changelist(model_admin, superuser, query)
        return set(changelist.queryset.values_list("sku", flat=True))

    assert skus("released_on__gte=2026-03-01&released_on__to=2026-03-30") == {"a"}
    assert skus("released_on__to=2026-03-31") == {"a", "b"}
    assert skus("released_on__isnull=True") == {"c"}
    assert skus("released_on__isnull=False&released_on__gte=2026-03-02") == {"b"}


@pytest.mark.parametrize(
    "query",
    [
        "placed_at__to=2026-13-45",
        "placed_at__to=yesterday",
        "placed_at__to=2026-12-01T10:00",
        "placed_at__gte=not-a-date",
        "placed_at__to=9999-12-31",
    ],
)
def test_malformed_dates_are_incorrect_lookups(superuser: User, query: str) -> None:
    with pytest.raises(IncorrectLookupParameters):
        _changelist(OrderDates(Order, admin.site), superuser, query)


def _range_choice(changelist: Any) -> dict[str, Any]:
    spec = next(s for s in changelist.filter_specs if isinstance(s, DateRangeListFilter))
    choices = list(spec.choices(changelist))
    assert sum(1 for choice in choices if choice.get("kora_range")) == 1
    last: dict[str, Any] = choices[-1]
    return last


def test_the_form_keeps_the_other_parameters(superuser: User) -> None:
    query = "status=paid&q=ada&o=1&p=2&placed_at__gte=2026-12-01&placed_at__to=2026-12-10"
    changelist = _changelist(OrderDates(Order, admin.site), superuser, query)
    choice = _range_choice(changelist)
    assert sorted(choice["hidden"]) == [("o", "1"), ("q", "ada"), ("status", "paid")]
    assert (choice["since_name"], choice["to_name"]) == ("placed_at__gte", "placed_at__to")
    assert (choice["since"], choice["to"]) == ("2026-12-01", "2026-12-10")


def test_a_shortcut_link_fills_the_form(superuser: User) -> None:
    query = "placed_at__gte=2026-12-01+00:00:00%2B00:00&placed_at__lt=2026-12-08+00:00:00%2B00:00"
    choice = _range_choice(_changelist(OrderDates(Order, admin.site), superuser, query))
    assert (choice["since"], choice["to"]) == ("2026-12-01", "2026-12-07")


def test_an_empty_form(superuser: User) -> None:
    choice = _range_choice(_changelist(OrderDates(Order, admin.site), superuser, ""))
    assert (choice["since"], choice["to"]) == ("", "")


def test_the_shortcuts_are_django_s(superuser: User) -> None:
    changelist = _changelist(OrderDates(Order, admin.site), superuser, "")
    spec = next(s for s in changelist.filter_specs if isinstance(s, DateRangeListFilter))
    links = [
        choice["display"] for choice in spec.choices(changelist) if not choice.get("kora_range")
    ]
    assert len(links) == 5  # Any date, Today, Past 7 days, This month, This year
    assert next(spec.choices(changelist))["selected"] is True


# --- Which list_filter entries are upgraded -------------------------------------------


def test_upgrade_entry() -> None:
    assert upgrade_entry(Order, "placed_at") == ("placed_at", DateRangeListFilter)
    assert upgrade_entry(Order, "customer__created_at") == (
        "customer__created_at",
        DateRangeListFilter,
    )
    assert upgrade_entry(Order, "status") == "status"
    assert upgrade_entry(Order, "no_such_field") == "no_such_field"
    explicit = ("placed_at", DateFieldListFilter)
    assert upgrade_entry(Order, explicit) is explicit
    assert upgrade_entry(Order, AllValuesFieldListFilter) is AllValuesFieldListFilter


def test_a_filter_registered_by_the_project_is_kept(monkeypatch: pytest.MonkeyPatch) -> None:
    class ProjectDateFilter(DateFieldListFilter):
        pass

    registered = list(FieldListFilter._field_list_filters)  # type: ignore[attr-defined]  # private
    monkeypatch.setattr(FieldListFilter, "_field_list_filters", registered)
    monkeypatch.setattr(FieldListFilter, "_take_priority_index", 0)
    FieldListFilter.register(
        lambda f: isinstance(f, models.DateField), ProjectDateFilter, take_priority=True
    )
    assert upgrade_entry(Order, "placed_at") == "placed_at"


def test_default_field_list_filter_without_any_match(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(FieldListFilter, "_field_list_filters", [])
    assert compat.default_field_list_filter(Order._meta.get_field("placed_at")) is None


def test_last_value() -> None:
    assert compat.last_value(["a", "b"]) == "b"
    assert compat.last_value([]) is None
    assert compat.last_value("a") == "a"


def test_the_mixin_upgrades_per_request(rf: RequestFactory) -> None:
    entries = OrderDates(Order, admin.site).get_list_filter(rf.get("/"))
    assert list(entries) == [("placed_at", DateRangeListFilter), "status"]


def test_the_mixin_keeps_django_s_value_on_error(
    rf: RequestFactory, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def broken(model: Any, entry: Any) -> Any:
        raise RuntimeError(entry)

    monkeypatch.setattr("kora.augment.features.date_range_filter.upgrade_entry", broken)
    with caplog.at_level(logging.ERROR, logger="kora"):
        assert OrderDates(Order, admin.site).get_list_filter(rf.get("/")) == (
            "placed_at",
            "status",
        )
    assert "date filters" in caplog.text


def _ctx(admin_class: type) -> AugmentContext:
    return AugmentContext(Order, admin_class, get_profile(Order), KoraSettings(), admin.site)


def test_the_feature_applies_only_to_admins_with_list_filter() -> None:
    feature = DateRangeFilterFeature()

    class NoFilters(admin.ModelAdmin):
        pass

    class Filters(admin.ModelAdmin):
        list_filter = ("placed_at",)

    class OtherFilters(admin.ModelAdmin):
        list_filter = ("status", ("placed_at", DateFieldListFilter))

    class Customised(admin.ModelAdmin):
        list_filter = ("placed_at",)

        def get_list_filter(self, request: Any) -> Any:
            return ("placed_at",)

    assert not feature.applies(_ctx(NoFilters))
    assert feature.applies(_ctx(Filters))
    assert not feature.applies(_ctx(OtherFilters))
    assert not feature.applies(_ctx(Customised))
    assert feature.mixin(_ctx(Filters)) is DateRangeFilterMixin


# --- The page -------------------------------------------------------------------------


@pytest.fixture
def shipment_filters(monkeypatch: pytest.MonkeyPatch) -> None:
    """Give the registered Shipment admin an explicit range filter (public API)."""
    monkeypatch.setattr(ShipmentAdmin, "list_filter", (("shipped_on", DateRangeListFilter),))


@pytest.mark.usefixtures("shipment_filters")
def test_the_page_shows_the_shortcuts_and_the_form(client: Client, superuser: User) -> None:
    client.force_login(superuser)
    response = client.get("/admin/testapp/shipment/?o=2&shipped_on__gte=2026-01-01")
    assert response.status_code == 200
    html = response.content.decode()
    assert "data-kora-date-range" in html
    assert '<input type="hidden" name="o" value="2">' in html
    assert 'name="shipped_on__gte" value="2026-01-01"' in html
    assert 'name="shipped_on__to" value=""' in html
    assert "Past 7 days" in html


@pytest.mark.usefixtures("shipment_filters")
def test_a_malformed_date_redirects_with_django_s_error_flag(
    client: Client, superuser: User
) -> None:
    client.force_login(superuser)
    response = client.get("/admin/testapp/shipment/?shipped_on__to=2026-02-30")
    assert response.status_code == 302
    assert response["Location"].endswith("?e=1")


@pytest.mark.usefixtures("shipment_filters")
def test_hidden_values_are_escaped(client: Client, superuser: User) -> None:
    client.force_login(superuser)
    response = client.get('/admin/testapp/shipment/?q="><script>x</script>')
    assert b"<script>x</script>" not in response.content
