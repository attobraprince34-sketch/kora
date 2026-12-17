import pytest
from django.db import DatabaseError, connection
from django.test.utils import CaptureQueriesContext

from kora.db import counting
from kora.db.backends.fallback import NoEstimateStrategy
from kora.db.backends.mysql import MySQLCountStrategy
from kora.db.backends.postgresql import PostgresCountStrategy
from tests.testapp.models import Category


@pytest.mark.parametrize(
    ("vendor", "strategy"),
    [
        ("postgresql", PostgresCountStrategy),
        ("mysql", MySQLCountStrategy),
        ("sqlite", NoEstimateStrategy),
        ("oracle", NoEstimateStrategy),
        ("anything", NoEstimateStrategy),
    ],
)
def test_strategy_for_vendor(vendor: str, strategy: type) -> None:
    assert isinstance(counting.strategy_for(vendor), strategy)


def test_fallback_never_estimates() -> None:
    assert NoEstimateStrategy().estimate(connection, "any_table") is None


@pytest.mark.django_db
def test_estimate_without_strategy_runs_no_query(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(counting, "strategy_for", lambda vendor: NoEstimateStrategy())
    with CaptureQueriesContext(connection) as queries:
        assert counting.estimate_rows(Category, "default") is None
    assert len(queries) == 0


class _Failing:
    uses_database = True

    def estimate(self, connection: object, table: str) -> int | None:
        raise DatabaseError("catalog unavailable")


class _Fixed:
    uses_database = True

    def __init__(self, value: int | None) -> None:
        self.value = value

    def estimate(self, connection: object, table: str) -> int | None:
        return self.value


@pytest.mark.django_db
def test_database_error_gives_none_and_keeps_the_transaction_usable(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setattr(counting, "strategy_for", lambda vendor: _Failing())
    assert counting.estimate_rows(Category, "default") is None
    assert "could not estimate rows of testapp.Category" in caplog.text
    assert Category.objects.count() == 0  # the outer transaction still works


@pytest.mark.django_db
def test_approximate_count_prefers_the_estimate_and_caches_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(counting, "strategy_for", lambda vendor: _Fixed(1234))
    assert counting.approximate_count(Category, "default") == 1234
    monkeypatch.setattr(counting, "strategy_for", lambda vendor: _Fixed(1))
    assert counting.approximate_count(Category, "default") == 1234


@pytest.mark.django_db
def test_approximate_count_falls_back_to_real_count(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(counting, "strategy_for", lambda vendor: _Fixed(None))
    Category.objects.create(name="A", slug="a")
    assert counting.approximate_count(Category, "default") == 1
    with CaptureQueriesContext(connection) as queries:
        assert counting.approximate_count(Category, "default") == 1
    assert len(queries) == 0
