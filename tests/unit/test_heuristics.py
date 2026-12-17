"""One test (at least) per detection rule, on unattached field instances."""

from typing import Any

import pytest
from django.contrib.auth.models import Group, User
from django.db import models

from kora.introspection import heuristics as h
from kora.introspection.heuristics import DateFieldInfo, DateReason, ForeignKeyInfo


def named(field: Any, name: str) -> Any:
    field.set_attributes_from_name(name)
    return field


def dt(name: str, **kwargs: Any) -> Any:
    return named(models.DateTimeField(**kwargs), name)


def d(name: str, **kwargs: Any) -> Any:
    return named(models.DateField(**kwargs), name)


def char(name: str, **kwargs: Any) -> Any:
    return named(models.CharField(max_length=50, **kwargs), name)


# ------------------------------------------------------------------ date field


def test_no_date_field() -> None:
    assert h.pick_date_field([char("name")]) is None


def test_auto_now_add_wins_over_known_name() -> None:
    fields = [dt("created_at"), dt("inserted", auto_now_add=True)]
    assert h.pick_date_field(fields) == DateFieldInfo("inserted", DateReason.AUTO_NOW_ADD, True)


def test_auto_now_add_on_date_only_field() -> None:
    info = h.pick_date_field([d("day", auto_now_add=True)])
    assert info == DateFieldInfo("day", DateReason.AUTO_NOW_ADD, False)


@pytest.mark.parametrize("name", h.KNOWN_DATE_NAMES)
def test_known_name_wins_over_position(name: str) -> None:
    fields = [dt("published"), dt(name)]
    assert h.pick_date_field(fields) == DateFieldInfo(name, DateReason.KNOWN_NAME, True)


def test_known_names_follow_priority_order() -> None:
    fields = [dt("date"), dt("timestamp"), dt("created")]
    info = h.pick_date_field(fields)
    assert info is not None
    assert info.name == "created"


def test_first_datetime_wins_over_earlier_date() -> None:
    fields = [d("birthday"), dt("placed_at"), dt("shipped_at")]
    assert h.pick_date_field(fields) == DateFieldInfo("placed_at", DateReason.FIRST_DATETIME, True)


def test_first_date_when_no_datetime() -> None:
    fields = [d("start"), d("end")]
    assert h.pick_date_field(fields) == DateFieldInfo("start", DateReason.FIRST_DATE, False)


def test_auto_now_is_never_chosen() -> None:
    assert h.pick_date_field([dt("updated_at", auto_now=True)]) is None
    fields = [dt("date", auto_now=True), dt("placed_at")]
    info = h.pick_date_field(fields)
    assert info is not None
    assert info.name == "placed_at"


def test_override_names_a_date_field() -> None:
    fields = [dt("created_at", auto_now_add=True), d("due")]
    assert h.date_override(fields, "due") == DateFieldInfo("due", DateReason.OVERRIDE, False)


def test_override_may_select_auto_now_field() -> None:
    info = h.date_override([dt("updated_at", auto_now=True)], "updated_at")
    assert info is not None
    assert info.reason is DateReason.OVERRIDE


@pytest.mark.parametrize("name", ["missing", "title"])
def test_override_rejects_missing_or_non_date(name: str) -> None:
    assert h.date_override([char("title")], name) is None


# ------------------------------------------------------------------ choices / booleans


def test_choice_fields() -> None:
    fields = [
        char("status", choices=[("a", "A")]),
        char("name"),
        named(models.IntegerField(choices=[(1, "One")]), "level"),
    ]
    assert h.choice_fields(fields) == ("status", "level")


def test_primary_key_and_relations_are_not_choices() -> None:
    pk = named(models.CharField(max_length=2, primary_key=True, choices=[("a", "A")]), "code")
    assert h.choice_fields([pk]) == ()


def test_boolean_fields() -> None:
    nullable = named(models.BooleanField(null=True), "maybe")
    fields = [named(models.BooleanField(), "is_active"), nullable, char("flag")]
    assert h.boolean_fields(fields) == ("is_active", "maybe")


# ------------------------------------------------------------------ numerics


def test_numeric_fields() -> None:
    fields = [
        named(models.IntegerField(), "quantity"),
        named(models.PositiveSmallIntegerField(), "rank"),
        named(models.BigIntegerField(), "views"),
        named(models.DecimalField(max_digits=5, decimal_places=2), "price"),
        named(models.FloatField(), "ratio"),
        char("name"),
    ]
    assert h.numeric_fields(fields) == ("quantity", "rank", "views", "price", "ratio")


def test_numeric_excludes_primary_key_choices_and_foreign_keys() -> None:
    fields = [
        named(models.BigAutoField(primary_key=True), "id"),
        named(models.IntegerField(choices=[(1, "x")]), "level"),
        named(models.ForeignKey(User, on_delete=models.CASCADE), "owner"),
    ]
    assert h.numeric_fields(fields) == ()


def test_boolean_is_not_numeric() -> None:
    assert h.numeric_fields([named(models.BooleanField(), "ok")]) == ()


# ------------------------------------------------------------------ foreign keys


def test_foreign_keys() -> None:
    fields = [
        named(models.ForeignKey(User, on_delete=models.CASCADE), "owner"),
        named(models.ForeignKey(Group, on_delete=models.SET_NULL, null=True), "group"),
        named(models.OneToOneField(User, on_delete=models.CASCADE), "profile_of"),
        char("name"),
    ]
    assert h.foreign_keys(fields) == (
        ForeignKeyInfo("owner", "auth.User", nullable=False),
        ForeignKeyInfo("group", "auth.Group", nullable=True),
        ForeignKeyInfo("profile_of", "auth.User", nullable=False),
    )


def test_parent_link_is_not_a_foreign_key() -> None:
    link = models.OneToOneField(User, on_delete=models.CASCADE, parent_link=True)
    assert h.foreign_keys([named(link, "user_ptr")]) == ()


def test_unresolved_lazy_reference_is_skipped() -> None:
    lazy = named(models.ForeignKey("nowhere.Missing", on_delete=models.CASCADE), "ghost")
    assert h.foreign_keys([lazy]) == ()


# ------------------------------------------------------------------ searchable


def test_searchable_text_fields_unique_first() -> None:
    fields = [
        char("first_name"),
        named(models.EmailField(unique=True), "email"),
        named(models.SlugField(), "slug"),
        named(models.TextField(), "bio"),
        named(models.IntegerField(), "age"),
    ]
    assert h.searchable_fields(fields) == ("email", "first_name", "slug")


@pytest.mark.parametrize(
    "name", ["password", "api_key", "reset_token", "client_secret", "pin_hash", "OTP_seed"]
)
def test_sensitive_fields_are_never_searchable(name: str) -> None:
    assert h.searchable_fields([char(name)]) == ()


def test_choice_text_fields_are_not_searchable() -> None:
    assert h.searchable_fields([char("status", choices=[("a", "A")])]) == ()
