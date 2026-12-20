"""Model icons guessed from names (kora.icons), and the sprite that draws them."""

import re
from pathlib import Path

import pytest
from django.contrib import admin
from django.contrib.admin.models import LogEntry
from django.contrib.auth.models import Group, User

import kora
from kora import icons
from tests.testapp.models import Category, Customer, Order, Shipment

SPRITE = Path(kora.__file__).parent / "static" / "kora" / "icons.svg"
BUILD = Path(__file__).parents[2] / "frontend" / "build.mjs"


def test_sprite_contains_exactly_the_known_icons() -> None:
    symbols = set(re.findall(r'<symbol id="([a-z0-9-]+)"', SPRITE.read_text(encoding="utf-8")))
    assert symbols == icons.ICONS


def test_build_script_lists_the_known_icons() -> None:
    source = BUILD.read_text(encoding="utf-8")
    listed = re.search(r"const ICONS = \[(.*?)\];", source, re.S)
    assert listed
    assert set(re.findall(r'"([a-z0-9-]+)"', listed.group(1))) == icons.ICONS


@pytest.mark.parametrize(
    ("model", "expected"),
    [
        (Category, "tags"),
        (Customer, "user-round"),
        (Order, "shopping-cart"),
        (Shipment, "truck"),
        (LogEntry, "activity"),
        (Group, "users"),
        (User, "user-round"),
    ],
)
def test_icon_is_guessed_from_the_model_names(model: type, expected: str) -> None:
    assert icons.icon_for_model(model) == expected


def test_unknown_names_get_the_default_icon() -> None:
    class Meta:
        object_name = "Zork"
        verbose_name = "zork"
        verbose_name_plural = "zorks"

    class Zork:
        _meta = Meta

    assert icons.icon_for_model(Zork) == icons.DEFAULT_ICON  # type: ignore[arg-type]  # duck-typed model


def test_admin_can_choose_its_icon(caplog: pytest.LogCaptureFixture) -> None:
    chosen = type("Chosen", (admin.ModelAdmin,), {"kora_icon": "star"})
    unknown = type("Unknown", (admin.ModelAdmin,), {"kora_icon": "not-an-icon"})
    assert icons.icon_for_model(Order, chosen(Order, admin.site)) == "star"
    assert icons.icon_for_model(Order, unknown(Order, admin.site)) == "shopping-cart"
    assert "not-an-icon" in caplog.text


def test_plural_forms_match() -> None:
    assert icons._forms("category") == ("category", "categorys", "categoryes", "categories")


def test_app_icons() -> None:
    assert icons.icon_for_app("auth") == "shield-check"
    assert icons.icon_for_app("shop") == "folder"
