from collections.abc import Callable
from typing import Any

import pytest
from django.contrib import admin
from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import RequestFactory
from django.utils import timezone, translation

from kora.dashboard.cache import cache_key, cached, invalidate, scope
from tests.testapp.admin import CustomerAdmin, OrderAdmin
from tests.testapp.models import Customer, Order


@pytest.fixture
def request_() -> Any:
    request = RequestFactory().get("/")
    request.user = User(pk=7)
    return request


def test_scope_is_global_unless_get_queryset_is_customised(request_: Any) -> None:
    plain = CustomerAdmin(Customer, admin.site)
    filtered = OrderAdmin(Order, admin.site)
    assert scope(request_, [plain]) == "global"
    assert scope(request_, [plain, filtered]) == "user:7"
    assert scope(request_, []) == "global"


def test_key_depends_on_parts_language_time_zone_and_generation() -> None:
    key = cache_key("kpi.a.b", 30)
    assert key.startswith("kora:")
    assert len(key) < 250
    assert " " not in key
    assert cache_key("kpi.a.b", 30) == key
    assert cache_key("kpi.a.b", 7) != key
    with translation.override("fr"):
        assert cache_key("kpi.a.b", 30) != key
    with timezone.override(
        "Africa/Abidjan" if timezone.get_current_timezone_name() != "Africa/Abidjan" else "UTC"
    ):
        assert cache_key("kpi.a.b", 30) != key
    invalidate()
    assert cache_key("kpi.a.b", 30) != key
    invalidate()  # the counter exists now: incremented in place


def _counter() -> tuple[Callable[[], int], list[int]]:
    calls: list[int] = []

    def compute() -> int:
        calls.append(1)
        return len(calls)

    return compute, calls


def test_cached_computes_once_per_key() -> None:
    compute, calls = _counter()
    assert cached(("w",), 60, compute) == 1
    assert cached(("w",), 60, compute) == 1
    assert len(calls) == 1
    invalidate()
    assert cached(("w",), 60, compute) == 2


def test_ttl_zero_disables_the_cache() -> None:
    compute, calls = _counter()
    cached(("w",), 0, compute)
    cached(("w",), 0, compute)
    assert len(calls) == 2


def test_broken_cache_backend_never_breaks(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def broken(*args: object, **kwargs: object) -> None:
        raise ConnectionError("cache down")

    compute, _ = _counter()
    monkeypatch.setattr(cache, "set", broken)
    assert cached(("w",), 60, compute) == 1
    assert "could not write" in caplog.text
    monkeypatch.setattr(cache, "get", broken)
    assert cached(("w",), 60, compute) == 2
    assert "could not read" in caplog.text
