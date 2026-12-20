"""Saved views: the bar of change lists and the palette data (the views live in the browser)."""

import json
import re

import pytest
from django.contrib import admin
from django.contrib.auth.models import AnonymousUser, User
from django.test import Client, RequestFactory, override_settings

from kora.ui import views_context, views_key

pytestmark = pytest.mark.django_db
LIST = "/admin/testapp/customer/"


def _json(html: str, element_id: str) -> dict[str, object]:
    match = re.search(
        rf'<script id="{element_id}" type="application/json">(.*?)</script>', html, re.S
    )
    assert match, element_id
    data: dict[str, object] = json.loads(match.group(1))
    return data


def test_one_key_per_site_and_user(rf: RequestFactory, superuser: User) -> None:
    request = rf.get("/")
    request.user = superuser
    assert views_key(admin.site, request) == f"kora.views.admin.{superuser.pk}"
    request.user = AnonymousUser()
    assert views_key(admin.site, request) == ""
    assert views_key(admin.site, None) == ""


def test_views_context_strings() -> None:
    data = views_context("kora.views.admin.1")
    assert data["key"] == "kora.views.admin.1"
    strings = data["strings"]
    assert isinstance(strings, dict)
    assert "%(name)s" in strings["delete"]
    assert "%(count)s" in strings["full"]


def test_change_lists_have_the_bar(client: Client, superuser: User) -> None:
    client.force_login(superuser)
    html = client.get(LIST).content.decode()
    assert 'data-kora-views data-kora-views-title="Customers"' in html
    assert _json(html, "kora-views-data")["key"] == f"kora.views.admin.{superuser.pk}"
    assert _json(html, "kora-palette-data")["viewsKey"] == f"kora.views.admin.{superuser.pk}"


def test_popups_have_no_bar(client: Client, superuser: User) -> None:
    client.force_login(superuser)
    html = client.get(f"{LIST}?_popup=1&_to_field=id").content.decode()
    assert "data-kora-views" not in html
    assert "kora-views-data" not in html


@override_settings(KORA={"saved_views": False})
def test_the_setting_turns_them_off(client: Client, superuser: User) -> None:
    client.force_login(superuser)
    html = client.get(LIST).content.decode()
    assert "data-kora-views" not in html
    assert _json(html, "kora-palette-data")["viewsKey"] == ""


def test_other_pages_have_no_bar(client: Client, superuser: User) -> None:
    client.force_login(superuser)
    assert "data-kora-views" not in client.get("/admin/").content.decode()
