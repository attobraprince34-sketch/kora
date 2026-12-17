"""Dashboard aggregations, run on every database of the matrix."""

import datetime
from decimal import Decimal
from typing import Any

import pytest
from django.utils import timezone

from kora.dashboard import queries
from kora.dashboard.queries import Period
from kora.introspection import get_profile
from tests.testapp.models import Category, Customer, Order, Product, Shipment

pytestmark = pytest.mark.django_db

UTC = datetime.timezone.utc
DAY = datetime.date(2026, 1, 10)


def at(day: int, hour: int = 12, minute: int = 0) -> datetime.datetime:
    return datetime.datetime(2026, 1, day, hour, minute, tzinfo=UTC)


@pytest.fixture
def customer() -> Customer:
    return Customer.objects.create(first_name="Ada", last_name="L", email="ada@example.com")


def order(customer: Customer, placed_at: datetime.datetime, **fields: Any) -> Order:
    return Order.objects.create(customer=customer, placed_at=placed_at, **fields)


def placed_at() -> Any:
    date_field = get_profile(Order).date_field
    assert date_field is not None
    return date_field


def test_period() -> None:
    period = Period(7, DAY)
    assert period.start == datetime.date(2026, 1, 4)
    assert period.previous_start == datetime.date(2025, 12, 28)
    assert period.dates()[0] == period.start
    assert period.dates()[-1] == DAY
    assert len(period.dates()) == 7


def test_daily_counts_are_bounded_and_zero_filled(customer: Customer) -> None:
    for moment in [at(3), at(4, 0, 0), at(4, 23, 59), at(8), at(10, 23, 59), at(11, 0, 0)]:
        order(customer, moment)
    period = Period(7, DAY)
    values = queries.daily_values(Order.objects.all(), placed_at(), period.start, period.end)
    assert values == {datetime.date(2026, 1, 4): 2, datetime.date(2026, 1, 8): 1, DAY: 1}
    assert queries.fill_days(values, period.dates()) == [2, 0, 0, 0, 1, 0, 1]


def test_days_follow_the_current_time_zone(customer: Customer) -> None:
    order(customer, at(10, 11, 30))  # 2026-01-11 01:30 in Kiritimati (UTC+14)
    queryset = Order.objects.all()
    utc_days = queries.daily_values(queryset, placed_at(), DAY, DAY + datetime.timedelta(days=1))
    assert utc_days == {DAY: 1}
    with timezone.override("Pacific/Kiritimati"):
        local = queries.daily_values(queryset, placed_at(), DAY, DAY + datetime.timedelta(days=1))
    assert local == {datetime.date(2026, 1, 11): 1}


def test_date_field_without_time(customer: Customer) -> None:
    paid = order(customer, at(1), status="paid")
    for day in [9, 9, 10]:
        Shipment.objects.create(order=paid, shipped_on=datetime.date(2026, 1, day))
    date_field = get_profile(Shipment).date_field
    assert date_field is not None
    assert not date_field.has_time
    values = queries.daily_values(Shipment.objects.all(), date_field, DAY, DAY)
    assert values == {DAY: 1}
    assert queries.daily_values(
        Shipment.objects.all(), date_field, datetime.date(2026, 1, 9), DAY
    ) == {
        datetime.date(2026, 1, 9): 2,
        DAY: 1,
    }


def test_sums_per_day_and_in_total(customer: Customer) -> None:
    order(customer, at(9), total=Decimal("10.50"))
    order(customer, at(9, 18), total=Decimal("4.25"))
    order(customer, at(10), total=Decimal(1))
    values = queries.daily_values(
        Order.objects.all(), placed_at(), DAY - datetime.timedelta(days=1), DAY, "total"
    )
    assert values == {datetime.date(2026, 1, 9): Decimal("14.75"), DAY: Decimal(1)}
    assert queries.total(Order.objects.all(), "total") == Decimal("15.75")
    assert queries.total(Order.objects.all()) == 3
    assert queries.total(Order.objects.none(), "total") == 0


def test_queryset_ordering_does_not_split_groups(customer: Customer) -> None:
    for status in ["paid", "paid", "pending"]:
        order(customer, at(10), status=status)
    ordered = Order.objects.order_by("-pk")
    assert queries.daily_values(ordered, placed_at(), DAY, DAY) == {DAY: 3}
    assert queries.group_counts(ordered, "status") == [("paid", 2), ("pending", 1)]


def test_group_counts_and_top_values(customer: Customer) -> None:
    other = Customer.objects.create(first_name="Bob", last_name="M", email="bob@example.com")
    for buyer in [customer, customer, other]:
        order(buyer, at(10))
    assert queries.top_values(Order.objects.all(), "customer", 1) == [(customer.pk, 2)]
    category = Category.objects.create(name="Books", slug="books")
    for active in [True, False, True]:
        Product.objects.create(
            name="P",
            sku=f"sku-{active}-{Product.objects.count()}",
            category=category,
            price=1,
            is_active=active,
        )
    assert queries.group_counts(Product.objects.all(), "is_active") == [(True, 2), (False, 1)]
    assert queries.group_counts(Product.objects.all(), "is_active", limit=1) == [(True, 2)]


def test_naive_datetimes_when_time_zone_support_is_off(customer: Customer, settings: Any) -> None:
    settings.USE_TZ = False
    Order.objects.create(customer=customer, placed_at=datetime.datetime(2026, 1, 10, 9))
    assert queries.daily_values(Order.objects.all(), placed_at(), DAY, DAY) == {DAY: 1}
    assert queries.today() == datetime.date.today()
