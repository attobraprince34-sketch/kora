"""Change lists on large tables: no COUNT(*) (database-independent, estimate mocked)."""

from typing import Any

import pytest
from django.contrib import admin
from django.contrib.auth.models import User
from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext

from kora import compat, paginator
from kora.augment import AugmentationEngine, default_registry
from kora.augment.features import estimated_count
from kora.conf import KoraSettings
from kora.paginator import EstimatedCountPaginator
from tests.testapp.models import Category


@pytest.fixture
def huge(monkeypatch: pytest.MonkeyPatch) -> None:
    """Pretend every table has a million rows according to the catalog."""
    monkeypatch.setattr(paginator, "estimate_rows", lambda model, using: 1_000_000)
    monkeypatch.setattr(estimated_count, "estimate_rows", lambda model, using: 1_000_000)


def _get(client: Client, user: User, url: str) -> tuple[Any, list[str]]:
    client.force_login(user)
    with CaptureQueriesContext(connection) as ctx:
        response = client.get(url)
    assert response.status_code == 200
    return response, [q["sql"].upper() for q in ctx.captured_queries]


def test_unfiltered_large_list_runs_no_count(client: Client, superuser: User, huge: None) -> None:
    Category.objects.create(name="Books", slug="books")
    response, queries = _get(client, superuser, "/admin/testapp/category/")
    changelist = response.context["cl"]
    assert changelist.result_count == 1_000_000
    assert changelist.paginator.is_estimated
    assert changelist.full_result_count is None
    assert not [q for q in queries if "COUNT(" in q and "TESTAPP_CATEGORY" in q]


def test_filtered_large_list_counts_matches_only(
    client: Client, superuser: User, huge: None
) -> None:
    Category.objects.create(name="Books", slug="books")
    Category.objects.create(name="Games", slug="games")
    response, queries = _get(client, superuser, "/admin/testapp/category/?q=Boo")
    changelist = response.context["cl"]
    assert (changelist.result_count, changelist.paginator.is_estimated) == (1, False)
    assert changelist.full_result_count is None
    counts = [q for q in queries if "COUNT(" in q and "TESTAPP_CATEGORY" in q]
    assert len(counts) == 1
    assert "WHERE" in counts[0]


def test_small_tables_keep_django_behaviour(client: Client, superuser: User) -> None:
    Category.objects.create(name="Books", slug="books")
    response, _ = _get(client, superuser, "/admin/testapp/category/?q=Boo")
    changelist = response.context["cl"]
    assert (changelist.result_count, changelist.full_result_count) == (1, 1)
    assert not changelist.paginator.is_estimated


def _augmented(admin_class: type) -> Any:
    site = admin.AdminSite(name="estimate_test")
    site.register(Category, admin_class)
    AugmentationEngine(default_registry(), KoraSettings()).augment_site(site)
    return compat.get_registry(site)[Category]


def test_custom_paginator_is_kept() -> None:
    class MyPaginator(EstimatedCountPaginator):
        pass

    admin_class = type("A", (admin.ModelAdmin,), {"paginator": MyPaginator})
    model_admin = _augmented(admin_class)
    assert model_admin.paginator is MyPaginator
    # Category has no FK: only the CSV export applies besides the paginator part.
    assert type(model_admin).kora_features == ("csv_export", "xlsx_export")


def test_custom_full_count_choice_is_kept(huge: None) -> None:
    model_admin = _augmented(type("A", (admin.ModelAdmin,), {"show_full_result_count": True}))
    assert model_admin.paginator is EstimatedCountPaginator
    assert model_admin.show_full_result_count is True
    assert not isinstance(model_admin, estimated_count.FullCountMixin)


def test_full_count_flag_cannot_be_set_on_an_instance(huge: None) -> None:
    model_admin = _augmented(admin.ModelAdmin)
    assert model_admin.show_full_result_count is False
    with pytest.raises(AttributeError, match="ModelAdmin class"):
        model_admin.show_full_result_count = True
