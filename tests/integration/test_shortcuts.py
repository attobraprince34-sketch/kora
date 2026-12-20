"""Keyboard shortcuts, palette commands and recently viewed objects (kept in the browser)."""

import json
import re

import pytest
from django.contrib import admin
from django.contrib.admin import AdminSite
from django.contrib.auth.models import AnonymousUser, User
from django.test import Client, RequestFactory, override_settings

from kora.ui import shortcuts_context, storage_key
from tests.conftest import grant
from tests.testapp.models import Customer

pytestmark = pytest.mark.django_db


def _json(html: str, element_id: str) -> dict[str, object]:
    match = re.search(
        rf'<script id="{element_id}" type="application/json">(.*?)</script>', html, re.S
    )
    assert match, element_id
    data: dict[str, object] = json.loads(match.group(1))
    return data


def _commands(html: str) -> list[str]:
    commands = _json(html, "kora-palette-data")["commands"]
    assert isinstance(commands, list)
    return [entry.get("command") or entry.get("url") for entry in commands]


def test_storage_keys_name_the_site_and_the_user(rf: RequestFactory, superuser: User) -> None:
    request = rf.get("/")
    request.user = superuser
    assert storage_key(admin.site, request, "recent") == f"kora.recent.admin.{superuser.pk}"
    request.user = AnonymousUser()
    assert storage_key(admin.site, request, "recent") == ""
    assert storage_key(admin.site, None, "recent") == ""


def test_shortcuts_context_points_home() -> None:
    data = shortcuts_context(admin.site)
    assert data["home"] == "/admin/"
    strings = data["strings"]
    assert isinstance(strings, dict)
    assert {"title", "close", "then", "palette", "search", "save", "help"} <= set(strings)


def test_pages_carry_the_shortcuts_and_the_commands(client: Client, superuser: User) -> None:
    client.force_login(superuser)
    html = client.get("/admin/").content.decode()
    assert _json(html, "kora-shortcuts-data")["home"] == "/admin/"
    palette = _json(html, "kora-palette-data")
    assert palette["recentKey"] == f"kora.recent.admin.{superuser.pk}"
    assert _commands(html) == ["theme", "shortcuts", "/admin/kora/doctor/", "logout"]


def test_other_staff_have_no_doctor_command(client: Client, staff_user: User) -> None:
    client.force_login(grant(staff_user, "view_customer"))
    assert _commands(client.get("/admin/").content.decode()) == ["theme", "shortcuts", "logout"]


@override_settings(KORA={"keyboard_shortcuts": False})
def test_the_setting_turns_the_shortcuts_off(client: Client, superuser: User) -> None:
    client.force_login(superuser)
    html = client.get("/admin/").content.decode()
    assert "kora-shortcuts-data" not in html
    assert "shortcuts" not in _commands(html)


@override_settings(KORA={"command_palette": False})
def test_without_the_palette_nothing_is_remembered(client: Client, superuser: User) -> None:
    customer = Customer.objects.create(first_name="Ada", last_name="L", email="ada@example.com")
    client.force_login(superuser)
    html = client.get(f"/admin/testapp/customer/{customer.pk}/change/").content.decode()
    assert "data-kora-recent" not in html
    assert "kora-palette-data" not in html


def test_change_forms_mark_the_object_as_viewed(client: Client, staff_user: User) -> None:
    customer = Customer.objects.create(
        first_name="Ada <b>", last_name="L", email="ada@example.com"
    )
    client.force_login(grant(staff_user, "view_customer"))
    html = client.get(f"/admin/testapp/customer/{customer.pk}/change/").content.decode()
    assert (
        f'data-kora-recent data-key="kora.recent.admin.{staff_user.pk}" '
        'data-label="Ada &lt;b&gt; L" data-model="Customer"'
    ) in html


def test_add_forms_and_popups_are_not_remembered(client: Client, superuser: User) -> None:
    customer = Customer.objects.create(first_name="Ada", last_name="L", email="ada@example.com")
    client.force_login(superuser)
    assert "data-kora-recent" not in client.get("/admin/testapp/customer/add/").content.decode()
    popup = client.get(f"/admin/testapp/customer/{customer.pk}/change/?_popup=1").content
    assert "data-kora-recent" not in popup.decode()


def test_a_site_without_urls_has_no_home_shortcut() -> None:
    assert shortcuts_context(AdminSite(name="elsewhere"))["home"] == ""
