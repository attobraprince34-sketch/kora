"""The custom widget API: registration rules and the payload of each kind."""

import datetime
from collections.abc import Iterable, Iterator
from decimal import Decimal
from typing import Any

import pytest
from django.contrib.auth.models import AnonymousUser, User
from django.core.exceptions import ImproperlyConfigured
from django.http import HttpRequest
from django.test import RequestFactory

from kora.dashboard import (
    DistributionWidget,
    Kpi,
    KpiWidget,
    ListWidget,
    Period,
    Row,
    Widget,
    custom,
    register,
    unregister,
)
from kora.dashboard.custom import allowed_specs, registered, safe_url
from kora.dashboard.widgets import WidgetKind

PERIOD = Period(7, datetime.date(2026, 12, 20))


@pytest.fixture(autouse=True)
def _empty_registry(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(custom, "_registry", {})


@pytest.fixture
def request_(rf: RequestFactory) -> HttpRequest:
    request = rf.get("/")
    request.user = AnonymousUser()
    return request


class OpenOrders(KpiWidget):
    title = "Open orders"
    models = ("testapp.Order",)

    def get_value(self, request: HttpRequest, period: Period) -> int:
        return 3


def test_register_uses_the_class_name_as_key() -> None:
    assert register(OpenOrders) is OpenOrders
    assert registered() == {"open_orders": OpenOrders}
    register(OpenOrders)  # registering twice is harmless
    unregister(OpenOrders)
    unregister(OpenOrders)
    assert registered() == {}


@pytest.mark.parametrize(
    ("attributes", "message"),
    [
        ({"key": "Bad-Key"}, "lower-case"),
        ({"title": ""}, "needs a title"),
        ({"models": "testapp.Order"}, "app_label.ModelName"),
        ({"models": ("Order",)}, "app_label.ModelName"),
    ],
)
def test_invalid_widgets_are_refused(attributes: dict[str, Any], message: str) -> None:
    widget = type("Broken", (OpenOrders,), attributes)
    with pytest.raises(ImproperlyConfigured, match=message):
        register(widget)


def test_only_concrete_kinds_can_be_registered() -> None:
    for widget in (Widget, type("Plain", (), {}), OpenOrders()):
        with pytest.raises(ImproperlyConfigured, match="must subclass"):
            register(widget)  # type: ignore[arg-type]  # deliberately wrong


def test_two_widgets_cannot_share_a_key() -> None:
    register(OpenOrders)
    other = type("Other", (OpenOrders,), {"key": "open_orders"})
    with pytest.raises(ImproperlyConfigured, match="already registered"):
        register(other)
    unregister(other)  # not the registered one: nothing happens
    assert registered() == {"open_orders": OpenOrders}


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("/admin/shop/", "/admin/shop/"),
        ("https://example.com/a?b=1", "https://example.com/a?b=1"),
        ("HTTP://example.com", "HTTP://example.com"),
        ("//evil.example", None),
        ("/\\evil.example", None),
        ("javascript:alert(1)", None),
        ("relative/path", None),
        ("/with space", None),
        ("", None),
        (None, None),
        (42, None),
    ],
)
def test_safe_url(url: object, expected: str | None) -> None:
    assert safe_url(url) == expected


def kpi(value: object, url: object = None) -> dict[str, Any]:
    class Card(KpiWidget):
        title = "Card"

        def get_value(self, request: HttpRequest, period: Period) -> Any:
            return value

        def get_url(self, request: HttpRequest) -> Any:
            return url

    return Card().payload(HttpRequest(), PERIOD)


def test_kpi_payloads() -> None:
    assert kpi(3) == {"value": 3, "approximate": False, "url": None}
    assert kpi(Decimal("2.5"), "/x/")["value"] == 2.5
    assert kpi(3, "javascript:x")["url"] is None
    assert kpi(Kpi(150, previous=100))["change"] == 50.0
    assert kpi(Kpi(5, previous=0))["change"] is None
    trend = kpi(Kpi(9, series=[1, 2, Decimal(3)]))
    assert trend["series"] == [1, 2, 3.0]
    assert trend["current"] == 9
    assert trend["change"] is None


@pytest.mark.parametrize("value", [True, "3", None, float("inf"), float("nan")])
def test_kpi_values_must_be_finite_numbers(value: object) -> None:
    with pytest.raises((TypeError, ValueError)):
        kpi(value)


def test_distribution_payload_merges_small_segments() -> None:
    class Shares(DistributionWidget):
        title = "Shares"
        uses_range = False

        def get_segments(self, request: HttpRequest, period: Period) -> Iterable[tuple[str, int]]:
            return [(f"s{n}", 10 - n) for n in range(7)]

    data = Shares().payload(HttpRequest(), PERIOD)
    assert [s["label"] for s in data["segments"]] == ["s0", "s1", "s2", "s3", "s4", "Other"]
    assert data["segments"][-1] == {"label": "Other", "value": 9, "other": True}
    assert data["total"] == sum(10 - n for n in range(7))
    assert data["ranged"] is False


def test_list_payload_accepts_rows_and_tuples() -> None:
    class Ranking(ListWidget):
        title = "Ranking"

        def get_rows(self, request: HttpRequest, period: Period) -> Iterator[Any]:
            yield Row("<b>first</b>", 3, "/a/")
            yield ("second", Decimal(2), "javascript:x")
            for n in range(20):
                yield ("x" * 300, n)

    data = Ranking().payload(HttpRequest(), PERIOD)
    rows = data["rows"]
    assert len(rows) == 10
    assert rows[0] == {"label": "<b>first</b>", "value": 3, "url": "/a/"}
    assert rows[1] == {"label": "second", "value": 2.0, "url": None}
    assert len(rows[2]["label"]) == 200
    assert data["ranged"] is True


def test_allowed_specs_follow_models_and_permissions(
    request_: HttpRequest, caplog: pytest.LogCaptureFixture
) -> None:
    class Anywhere(KpiWidget):
        title = "Anywhere"
        uses_range = False

    class Refused(KpiWidget):
        title = "Refused"

        def has_permission(self, request: HttpRequest) -> bool:
            return False

    class Broken(KpiWidget):
        title = "Broken"
        models = ("testapp.Order",)

        def has_permission(self, request: HttpRequest) -> bool:
            raise RuntimeError

    for widget in (OpenOrders, Anywhere, Refused, Broken):
        register(widget)
    assert allowed_specs(request_, set()) == ()
    specs = allowed_specs(request_, {"testapp.Order"})
    assert [s.id for s in specs] == ["custom.open_orders"]
    assert specs[0].kind is WidgetKind.KPI
    assert specs[0].models == ("testapp.Order",)
    assert "could not check the permission of widget broken" in caplog.text

    request_.user = User(is_superuser=True)
    specs = allowed_specs(request_, {"testapp.Order"})
    assert [s.id for s in specs] == ["custom.open_orders", "custom.anywhere"]
    assert specs[1].uses_range is False


def test_at_most_twelve_widgets(request_: HttpRequest) -> None:
    for n in range(15):
        register(type(f"Card{n}", (OpenOrders,), {}))
    assert len(allowed_specs(request_, {"testapp.Order"})) == custom.MAX_WIDGETS
