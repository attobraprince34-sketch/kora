"""Count strategies on real PostgreSQL and MySQL servers (KORA_TEST_DB=postgres|mysql)."""

from typing import Any

import pytest
from django.contrib.auth.models import User
from django.db import connection
from django.test import Client, override_settings
from django.test.utils import CaptureQueriesContext

from kora.db.counting import estimate_rows, strategy_for
from tests.testapp.models import Category, Supplier

postgres_only = pytest.mark.skipif(
    connection.vendor != "postgresql", reason="needs a PostgreSQL server (KORA_TEST_DB=postgres)"
)
mysql_only = pytest.mark.skipif(
    connection.vendor != "mysql", reason="needs a MySQL server (KORA_TEST_DB=mysql)"
)


def _create_categories(count: int) -> None:
    Category.objects.bulk_create(Category(name=f"C{i}", slug=f"c{i}") for i in range(count))


def _analyze(table: str) -> None:
    with connection.cursor() as cursor:
        if connection.vendor == "postgresql":
            cursor.execute(f"ANALYZE {connection.ops.quote_name(table)}")
        else:
            cursor.execute(f"ANALYZE TABLE {connection.ops.quote_name(table)}")
            cursor.execute("SET SESSION information_schema_stats_expiry = 0")


def _changelist_queries(client: Client, user: User) -> list[str]:
    client.force_login(user)
    with CaptureQueriesContext(connection) as ctx:
        response = client.get("/admin/testapp/category/")
    assert response.status_code == 200
    assert response.context["cl"].paginator.is_estimated
    return [q["sql"].upper() for q in ctx.captured_queries]


@postgres_only
@pytest.mark.django_db
def test_postgres_estimate_after_analyze() -> None:
    _create_categories(30)
    _analyze(Category._meta.db_table)
    assert estimate_rows(Category, "default") == 30


@postgres_only
@pytest.mark.django_db
def test_postgres_never_analysed_or_unknown_table() -> None:
    assert estimate_rows(Supplier, "default") is None
    assert strategy_for("postgresql").estimate(connection, "no_such_table") is None


@postgres_only
@pytest.mark.django_db
@override_settings(KORA={"estimated_count_threshold": 10})
def test_postgres_changelist_has_no_count(client: Client, superuser: User) -> None:
    _create_categories(30)
    _analyze(Category._meta.db_table)
    queries = _changelist_queries(client, superuser)
    assert not [q for q in queries if "COUNT(" in q]


@mysql_only
@pytest.mark.django_db(transaction=True)  # ANALYZE TABLE commits implicitly
def test_mysql_estimate_after_analyze() -> None:
    _create_categories(30)
    _analyze(Category._meta.db_table)
    estimate = estimate_rows(Category, "default")
    assert estimate is not None
    assert estimate > 0
    assert strategy_for("mysql").estimate(connection, "no_such_table") is None


@mysql_only
@pytest.mark.django_db(transaction=True)
@override_settings(KORA={"estimated_count_threshold": 1})
def test_mysql_changelist_has_no_count(client: Client, superuser: Any) -> None:
    _create_categories(30)
    _analyze(Category._meta.db_table)
    queries = _changelist_queries(client, superuser)
    assert not [q for q in queries if "COUNT(" in q]
