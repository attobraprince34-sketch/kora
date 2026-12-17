import logging
from collections.abc import Iterator

import pytest
from django.contrib.auth.models import Group, Permission, User
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.db import models
from django.test.utils import isolate_apps

from kora.introspection import DateReason, ForeignKeyInfo, ModelProfile, build_profile, get_profile
from kora.introspection import profile as profile_module
from tests.testapp.models import Customer, Order, Product, Shipment, Tag


@pytest.fixture(autouse=True)
def _clear_cache() -> Iterator[None]:
    get_profile.cache_clear()
    yield
    get_profile.cache_clear()


def test_profile_of_a_rich_model() -> None:
    profile = build_profile(Product)
    assert profile.label == "testapp.Product"
    assert profile.date_field is not None
    assert (profile.date_field.name, profile.date_field.reason) == (
        "released_on",
        DateReason.FIRST_DATE,
    )
    assert profile.choice_fields == ("status",)
    assert profile.boolean_fields == ("is_active",)
    assert profile.numeric_fields == ("price", "stock")
    assert profile.foreign_keys == (ForeignKeyInfo("category", "testapp.Category", False),)
    assert profile.searchable_fields == ("sku", "name")


def test_auto_now_add_model() -> None:
    profile = build_profile(Customer)
    assert profile.date_field is not None
    assert profile.date_field.reason is DateReason.AUTO_NOW_ADD
    assert profile.searchable_fields == ("email", "first_name", "last_name")


def test_updated_at_is_ignored_for_order() -> None:
    profile = build_profile(Order)
    assert profile.date_field is not None
    assert profile.date_field.name == "placed_at"


def test_model_without_date() -> None:
    assert build_profile(Tag).date_field is None


def test_fk_to_unregistered_model_is_still_listed() -> None:
    labels = [fk.related_label for fk in build_profile(Shipment).foreign_keys]
    assert labels == ["testapp.Order", "testapp.Supplier"]


def test_user_model_never_exposes_password() -> None:
    profile = build_profile(User)
    assert "password" not in profile.searchable_fields
    assert profile.searchable_fields[0] == "username"
    assert profile.date_field is not None
    assert profile.date_field.name == "date_joined"
    assert profile.boolean_fields == ("is_superuser", "is_staff", "is_active")


def test_override_date_field() -> None:
    profile = build_profile(Order, date_field="updated_at")
    assert profile.date_field is not None
    assert (profile.date_field.name, profile.date_field.reason) == (
        "updated_at",
        DateReason.OVERRIDE,
    )


def test_invalid_override_falls_back_to_heuristics() -> None:
    profile = build_profile(Order, date_field="total")
    assert profile.date_field is not None
    assert profile.date_field.name == "placed_at"


@pytest.mark.django_db
def test_build_profile_is_query_free(django_assert_num_queries) -> None:
    with django_assert_num_queries(0):
        for model in (User, Group, Permission, ContentType, Product, Order, Shipment):
            build_profile(model)


@isolate_apps("tests.testapp")
def test_multi_table_inheritance_and_proxy() -> None:
    class Place(models.Model):
        name = models.CharField(max_length=50)

        class Meta:
            app_label = "testapp"

    class Restaurant(Place):
        opened_on = models.DateField()

        class Meta:
            app_label = "testapp"

    class PlaceProxy(Place):
        class Meta:
            app_label = "testapp"
            proxy = True

    restaurant = build_profile(Restaurant)
    assert restaurant.foreign_keys == ()  # the place_ptr parent link is ignored
    assert restaurant.searchable_fields == ("name",)
    assert restaurant.date_field is not None
    assert restaurant.date_field.name == "opened_on"
    assert build_profile(PlaceProxy).searchable_fields == ("name",)


@isolate_apps("tests.testapp")
def test_generic_foreign_key_and_json_are_ignored() -> None:
    class Bookmark(models.Model):
        content_type = models.ForeignKey(ContentType, on_delete=models.CASCADE)
        object_id = models.PositiveIntegerField()
        target = GenericForeignKey("content_type", "object_id")
        payload = models.JSONField(default=dict)

        class Meta:
            app_label = "testapp"

    profile = build_profile(Bookmark)
    assert [fk.name for fk in profile.foreign_keys] == ["content_type"]
    assert profile.numeric_fields == ("object_id",)
    assert profile.searchable_fields == ()
    assert profile.choice_fields == ()


@isolate_apps("tests.testapp")
def test_unmanaged_model() -> None:
    class Legacy(models.Model):
        code = models.CharField(max_length=10, unique=True)
        timestamp = models.DateTimeField()

        class Meta:
            app_label = "testapp"
            managed = False

    profile = build_profile(Legacy)
    assert profile.searchable_fields == ("code",)
    assert profile.date_field is not None
    assert profile.date_field.reason is DateReason.KNOWN_NAME


def test_get_profile_is_cached() -> None:
    assert get_profile(Product) is get_profile(Product)
    assert get_profile(Order, "updated_at") is not get_profile(Order)


def test_get_profile_never_raises(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def explode(model: object, date_field: object = None) -> ModelProfile:
        raise RuntimeError("broken model")

    monkeypatch.setattr(profile_module, "build_profile", explode)
    with caplog.at_level(logging.ERROR, logger="kora"):
        profile = get_profile(Product)
    assert profile == ModelProfile(model=Product)
    assert "could not introspect testapp.Product" in caplog.text
