"""Choosing the image of a model and building a safe URL for it (ADR 0019)."""

import logging
from typing import Any

import pytest
from django.contrib import admin

from kora.images import chosen_image_field, image_url, is_safe_url, thumbnail_html
from kora.introspection import build_profile
from kora.introspection.heuristics import image_fields
from tests.testapp.models import Brand, Product

IMAGES = ("logo", "banner")


def test_image_fields_are_found_in_declaration_order() -> None:
    assert image_fields(Brand._meta.concrete_fields) == IMAGES
    assert build_profile(Brand).image_fields == IMAGES
    assert build_profile(Product).image_fields == ()


@pytest.mark.parametrize(
    ("attrs", "expected"),
    [
        ({}, "logo"),
        ({"kora_image_field": "banner"}, "banner"),
        ({"kora_image_field": None}, None),
        ({"kora_image_field": "name"}, "logo"),  # not an image: kora.E005, first image
        ({"kora_image_field": 3}, "logo"),
    ],
)
def test_chosen_image_field(attrs: dict[str, Any], expected: str | None) -> None:
    admin_class = type("A", (admin.ModelAdmin,), attrs)
    assert chosen_image_field(admin_class, IMAGES) == expected


def test_no_image_field_means_no_choice() -> None:
    assert chosen_image_field(admin.ModelAdmin, ()) is None
    assert (
        chosen_image_field(type("A", (admin.ModelAdmin,), {"kora_image_field": "x"}), ()) is None
    )


@pytest.mark.parametrize(
    "url",
    ["/media/a.png", "media/a.png", "https://cdn.example.com/a.png", "HTTP://x/a.png", "//cdn/a"],
)
def test_safe_urls(url: str) -> None:
    assert is_safe_url(url)


@pytest.mark.parametrize(
    "url",
    ["javascript:alert(1)", "JavaScript:alert(1)", "data:image/png;base64,AAAA", "ftp://x/a.png"],
)
def test_unsafe_urls(url: str) -> None:
    assert not is_safe_url(url)


def test_malformed_url_is_unsafe() -> None:
    assert not is_safe_url("http://[::1")


def _admin(**attrs: Any) -> Any:
    return type("BrandAdmin", (admin.ModelAdmin,), attrs)(Brand, admin.AdminSite())


def test_url_of_the_stored_file() -> None:
    assert image_url(_admin(), Brand(logo="brands/acme.png"), "logo") == "/media/brands/acme.png"


def test_empty_file_has_no_url() -> None:
    assert image_url(_admin(), Brand(), "logo") is None


def test_admin_hook_gives_the_url() -> None:
    model_admin = _admin(kora_image_url=lambda self, obj: f"/thumbs/{obj.name}.webp")
    assert image_url(model_admin, Brand(name="acme"), "logo") == "/thumbs/acme.webp"
    assert image_url(_admin(kora_image_url=lambda self, obj: None), Brand(), "logo") is None


def test_unsafe_url_is_dropped(caplog: pytest.LogCaptureFixture) -> None:
    model_admin = _admin(kora_image_url=lambda self, obj: "javascript:alert(1)")
    with caplog.at_level(logging.WARNING, logger="kora"):
        assert image_url(model_admin, Brand(), "logo") is None
    assert "unsafe image URL" in caplog.text


def test_non_text_url_is_dropped() -> None:
    assert image_url(_admin(kora_image_url=lambda self, obj: 42), Brand(), "logo") is None


def test_storage_error_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    def explode(self: Any, obj: Any) -> str:
        raise OSError("storage down")

    with caplog.at_level(logging.ERROR, logger="kora"):
        assert image_url(_admin(kora_image_url=explode), Brand(), "logo") is None
    assert "could not read the image of testapp.Brand" in caplog.text


def test_thumbnail_html_escapes_the_url() -> None:
    model_admin = _admin(kora_image_url=lambda self, obj: '/a.png?x="><script>')
    html = thumbnail_html(model_admin, Brand(), "logo")
    assert html == (
        '<img class="kora-thumb" src="/a.png?x=&quot;&gt;&lt;script&gt;" alt="" width="40"'
        ' height="40" loading="lazy" decoding="async">'
    )


def test_thumbnail_html_without_image_is_the_empty_value() -> None:
    assert thumbnail_html(_admin(empty_value_display="(none)"), Brand(), "logo") == "(none)"
