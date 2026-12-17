"""Defensive paths of the dashboard service, called directly."""

import datetime
from typing import Any

import pytest
from django.contrib import admin
from django.contrib.auth.models import User
from django.http import Http404
from django.test import RequestFactory

from kora import compat
from kora.conf import KoraSettings
from kora.dashboard import payloads
from kora.dashboard.queries import Period
from kora.dashboard.service import DashboardRequest
from kora.dashboard.widgets import WidgetKind, WidgetSpec
from kora.permissions import visible_model_admins
from tests.testapp.models import Category, Customer, Order, Tag

pytestmark = pytest.mark.django_db

PERIOD = Period(7, datetime.date(2026, 1, 10))


@pytest.fixture
def context(superuser: User) -> DashboardRequest:
    request = RequestFactory().get("/admin/")
    request.user = superuser
    return DashboardRequest.build(request, admin.site, KoraSettings())


def test_broken_permission_methods_never_grant_access(
    superuser: User, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def explode(request: Any) -> bool:
        raise RuntimeError("boom")

    monkeypatch.setattr(compat.get_registry(admin.site)[Customer], "has_view_permission", explode)
    request = RequestFactory().get("/")
    request.user = superuser
    visible = visible_model_admins(request, admin.site)
    assert Customer not in visible
    assert Order in visible
    assert "could not check permissions" in caplog.text


def test_lookup_and_urls(context: DashboardRequest) -> None:
    with pytest.raises(Http404):
        context.lookup("testapp.Supplier")  # not registered
    model, _ = context.lookup("testapp.Customer")
    assert context.admin_url(model, "changelist") == "/admin/testapp/customer/"
    assert context.admin_url(model, "nope") is None


def test_models_without_a_date(context: DashboardRequest) -> None:
    category = Category.objects.create(name="Books", slug="books")
    Tag.objects.create(label="new", category=category)
    Tag.objects.create(label="old")
    kpi = payloads.kpi(context, WidgetSpec(WidgetKind.KPI, "Tags", ("testapp.Tag",)), PERIOD)
    assert kpi == {"value": 2, "approximate": False, "url": "/admin/testapp/tag/"}
    series = payloads.timeseries(
        context, WidgetSpec(WidgetKind.TIMESERIES, "", ("testapp.Tag",)), PERIOD
    )
    assert series["series"] == []
    top = payloads.top(
        context, WidgetSpec(WidgetKind.TOP, "", ("testapp.Tag",), "category"), PERIOD
    )
    assert top["ranged"] is False  # all time: Tag has no reference date
    assert [row["label"] for row in top["rows"]] == ["Books"]
