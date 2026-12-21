"""Image previews on change forms and in inlines (ADR 0019)."""

import io
import logging
from pathlib import Path
from typing import Any

import pytest
from django import forms
from django.contrib import admin
from django.contrib.admin.widgets import AdminFileWidget
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import models
from django.db.models.fields.files import FieldFile
from django.test import Client, RequestFactory
from PIL import Image

from kora import compat
from kora.augment import AugmentationEngine
from kora.augment.features.fk_autocomplete import FkAutocompleteMixin
from kora.augment.features.image_preview import (
    ImagePreviewMixin,
    KoraImageInput,
    augmented_inline,
)
from kora.augment.registry import default_registry
from kora.conf import KoraSettings
from kora.images import file_url
from tests.conftest import grant
from tests.testapp.admin import BrandPhotoInline
from tests.testapp.models import Brand, BrandPhoto, Order, OrderLine

pytestmark = pytest.mark.django_db

ADD = "/admin/testapp/brand/add/"
BOX = "data-kora-image-input"


def _png() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (8, 8), "#2f5bea").save(buffer, "PNG")
    return buffer.getvalue()


@pytest.fixture(autouse=True)
def _media(settings: Any, tmp_path: Path) -> None:
    settings.MEDIA_ROOT = tmp_path


def _field_file(name: str, url: object = None) -> FieldFile:
    field = Brand._meta.get_field("logo")
    if url is None:
        return FieldFile(Brand(), field, name)

    class _File(FieldFile):
        @property
        def url(self) -> str:
            if isinstance(url, Exception):
                raise url
            return str(url)

    return _File(Brand(), field, name)


# ------------------------------------------------------------------ the widget


def test_widget_shows_the_stored_image_above_djangos_input() -> None:
    html = KoraImageInput().render("logo", _field_file("brands/acme.png"))
    assert html.startswith(f'<div class="kora-image-input" {BOX}>')
    assert '<img class="kora-image-preview" alt="" src="/media/brands/acme.png">' in html
    assert 'class="file-upload"' in html  # Django's own markup, kept
    assert 'href="/media/brands/acme.png"' in html
    assert 'name="logo-clear"' in html


def test_widget_without_image_has_a_hidden_preview() -> None:
    html = KoraImageInput().render("logo", None)
    assert '<img class="kora-image-preview" alt="" hidden>' in html
    assert 'type="file" name="logo"' in html


@pytest.mark.parametrize("value", [None, "", "brands/a.png", SimpleUploadedFile("a.png", b"x")])
def test_file_url_only_for_stored_files(value: object) -> None:
    expected = "/media/brands/a.png" if value == "brands/a.png" else None
    file = _field_file(value) if isinstance(value, str) else value
    assert file_url(file) == expected


def test_file_url_refuses_unsafe_urls() -> None:
    assert file_url(_field_file("a.png", "javascript:alert(1)")) is None


def test_file_url_survives_storage_errors(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.ERROR, logger="kora"):
        assert file_url(_field_file("a.png", OSError("down"))) is None
    assert "could not read the URL of the file 'a.png'" in caplog.text


# ------------------------------------------------------------------ the admin's pages


def test_add_form_previews_the_form_and_inline_images(client: Client, superuser: User) -> None:
    client.force_login(superuser)
    html = client.get(ADD).content.decode()
    # logo, banner, the inline's first row and its empty template row
    assert html.count(BOX) == 4
    assert 'name="photos-0-image"' in html
    assert 'name="photos-__prefix__-image"' in html


def test_change_form_shows_the_stored_image(client: Client, superuser: User) -> None:
    acme = Brand.objects.create(name="Acme", logo="brands/acme.png")
    BrandPhoto.objects.create(brand=acme, image="photos/shop.jpg")
    client.force_login(superuser)
    html = client.get(f"/admin/testapp/brand/{acme.pk}/change/").content.decode()
    assert 'class="kora-image-preview" alt="" src="/media/brands/acme.png"' in html
    assert 'class="kora-image-preview" alt="" src="/media/photos/shop.jpg"' in html
    assert " style=" not in html.split('id="content"')[1].split("</form>")[0]


def test_upload_then_clear(client: Client, superuser: User, settings: Any) -> None:
    client.force_login(superuser)
    response = client.post(
        ADD,
        {
            "name": "Acme",
            "logo": SimpleUploadedFile("acme.png", _png(), "image/png"),
            "photos-TOTAL_FORMS": "0",
            "photos-INITIAL_FORMS": "0",
        },
    )
    assert response.status_code == 302
    acme = Brand.objects.get()
    assert acme.logo.name == "brands/acme.png"
    assert (Path(settings.MEDIA_ROOT) / "brands" / "acme.png").is_file()
    change = f"/admin/testapp/brand/{acme.pk}/change/"
    assert 'src="/media/brands/acme.png"' in client.get(change).content.decode()
    response = client.post(
        change,
        {
            "name": "Acme",
            "logo-clear": "on",
            "photos-TOTAL_FORMS": "0",
            "photos-INITIAL_FORMS": "0",
        },
    )
    assert response.status_code == 302
    acme.refresh_from_db()
    assert not acme.logo


def test_invalid_upload_keeps_djangos_error(client: Client, superuser: User) -> None:
    client.force_login(superuser)
    response = client.post(
        ADD,
        {
            "name": "Acme",
            "logo": SimpleUploadedFile("acme.png", b"not an image", "image/png"),
            "photos-TOTAL_FORMS": "0",
            "photos-INITIAL_FORMS": "0",
        },
    )
    assert response.status_code == 200
    html = response.content.decode()
    assert "errorlist" in html
    assert '<img class="kora-image-preview" alt="" hidden>' in html


def test_view_only_user_sees_djangos_read_only_link(client: Client, staff_user: User) -> None:
    acme = Brand.objects.create(name="Acme", logo="brands/acme.png")
    client.force_login(grant(staff_user, "view_brand"))
    response = client.get(f"/admin/testapp/brand/{acme.pk}/change/")
    assert response.status_code == 200
    html = response.content.decode()
    assert BOX not in html
    assert 'href="/media/brands/acme.png"' in html


# ------------------------------------------------------------------ never override


def _augment(model: type, admin_class: type) -> tuple[Any, Any]:
    site = admin.AdminSite(name="preview_test")
    site.register(model, admin_class)
    (result,) = AugmentationEngine(default_registry(), KoraSettings()).augment_site(site)
    return result, compat.get_registry(site)[model]


def _logo_widget(model_admin: Any) -> forms.Widget:
    request = RequestFactory().get("/")
    formfield = model_admin.formfield_for_dbfield(Brand._meta.get_field("logo"), request)
    widget: forms.Widget = formfield.widget
    return widget


def test_the_admins_own_form() -> None:
    result, model_admin = _augment(Brand, admin.ModelAdmin)
    assert "image_preview" in result.features
    assert type(_logo_widget(model_admin)) is KoraImageInput
    request = RequestFactory().get("/")
    name = model_admin.formfield_for_dbfield(Brand._meta.get_field("name"), request)
    assert type(name.widget) is not KoraImageInput


def test_required_image_stays_required() -> None:
    _, model_admin = _augment(BrandPhoto, admin.ModelAdmin)
    request = RequestFactory().get("/")
    formfield = model_admin.formfield_for_dbfield(BrandPhoto._meta.get_field("image"), request)
    assert type(formfield.widget) is KoraImageInput
    assert formfield.widget.is_required
    assert formfield.widget.attrs["accept"] == "image/*"


def test_developer_widgets_are_kept() -> None:
    overrides = {models.ImageField: {"widget": forms.ClearableFileInput}}
    admin_class = type("A", (admin.ModelAdmin,), {"formfield_overrides": overrides})
    _, model_admin = _augment(Brand, admin_class)
    assert type(_logo_widget(model_admin)) is forms.ClearableFileInput


@pytest.mark.parametrize(
    "attrs",
    [
        {"formfield_for_dbfield": lambda self, db_field, request, **kw: None},
        {"kora_disabled_features": ("image_preview",)},
    ],
)
def test_customised_or_disabled(attrs: dict[str, Any]) -> None:
    result, _ = _augment(Brand, type("A", (admin.ModelAdmin,), attrs))
    assert "image_preview" not in result.features


def test_globally_disabled() -> None:
    site = admin.AdminSite(name="preview_test")
    site.register(Brand)
    settings = KoraSettings(disabled_features=frozenset({"image_preview"}))
    (result,) = AugmentationEngine(default_registry(), settings).augment_site(site)
    assert "image_preview" not in result.features
    assert type(_logo_widget(compat.get_registry(site)[Brand])) is AdminFileWidget


def test_models_without_images_are_left_alone() -> None:
    inline = type("Lines", (admin.TabularInline,), {"model": OrderLine})
    result, _ = _augment(Order, type("A", (admin.ModelAdmin,), {"inlines": [inline]}))
    assert "image_preview" not in result.features


# ------------------------------------------------------------------ inlines


def _inlines(model_admin: Any) -> list[type]:
    inlines: list[type] = model_admin.get_inlines(RequestFactory().get("/"), None)
    return inlines


def test_inline_gets_previews_and_keeps_fk_autocomplete() -> None:
    (inline,) = _inlines(compat.get_registry(admin.site)[Brand])
    assert issubclass(inline, ImagePreviewMixin)
    assert issubclass(inline, FkAutocompleteMixin)
    assert issubclass(inline, BrandPhotoInline)
    assert inline.kora_original_class is BrandPhotoInline  # type: ignore[attr-defined]
    assert inline.__qualname__ == "KoraBrandPhotoInline"
    assert augmented_inline(inline) is inline  # never wrapped twice


def test_inlines_only_when_the_form_is_the_developers() -> None:
    attrs = {
        "inlines": (BrandPhotoInline,),
        "formfield_for_dbfield": admin.ModelAdmin.formfield_for_dbfield,
    }
    result, model_admin = _augment(Brand, type("A", (admin.ModelAdmin,), attrs))
    assert "image_preview" in result.features
    assert type(_logo_widget(model_admin)) is AdminFileWidget
    (inline,) = _inlines(model_admin)
    assert issubclass(inline, ImagePreviewMixin)


@pytest.mark.parametrize(
    "attrs",
    [
        {"kora_disabled_features": ("image_preview",)},
        {"kora_enabled": False},
        {"formfield_for_dbfield": lambda self, db_field, request, **kw: None},
    ],
)
def test_inline_opt_out(attrs: dict[str, Any]) -> None:
    inline = type("Photos", (admin.TabularInline,), {"model": BrandPhoto, **attrs})
    assert augmented_inline(inline) is inline


def test_customised_get_inlines_is_kept() -> None:
    attrs = {"get_inlines": lambda self, request, obj: [BrandPhotoInline]}
    _, model_admin = _augment(Brand, type("A", (admin.ModelAdmin,), attrs))
    assert _inlines(model_admin) == [BrandPhotoInline]


def test_broken_inline_is_kept(caplog: pytest.LogCaptureFixture) -> None:
    class Fragile(admin.TabularInline):
        model = BrandPhoto

        def __init_subclass__(cls, **kwargs: object) -> None:
            raise TypeError("no subclass")

    with caplog.at_level(logging.ERROR, logger="kora"):
        assert augmented_inline(Fragile) is Fragile
    assert "could not augment the inline" in caplog.text
