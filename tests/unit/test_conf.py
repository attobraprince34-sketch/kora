from dataclasses import fields

import pytest
from django.test import override_settings

from kora import conf
from kora.conf import (
    DEFAULT_ACCENT,
    KoraSettings,
    get_setting_issues,
    get_settings,
    parse_settings,
)


def test_every_setting_has_a_validator() -> None:
    assert set(conf._VALIDATORS) == {f.name for f in fields(KoraSettings)}


def test_absent_setting_gives_defaults_without_issue() -> None:
    assert parse_settings(None) == (KoraSettings(), ())


def test_defaults_match_the_documented_contract() -> None:
    defaults = KoraSettings()
    assert defaults.brand is None
    assert defaults.logo is None
    assert defaults.accent == DEFAULT_ACCENT
    assert defaults.dashboard is True
    assert defaults.command_palette is True
    assert defaults.estimated_count_threshold == 100_000
    assert defaults.fk_autocomplete_threshold == 500
    assert defaults.dashboard_cache_ttl == 300
    assert defaults.disabled_features == frozenset()


def test_full_valid_configuration() -> None:
    raw = {
        "brand": "Mon projet",
        "logo": "img/logo.svg",
        "accent": "#10B981",
        "dashboard": False,
        "command_palette": False,
        "estimated_count_threshold": 5_000,
        "fk_autocomplete_threshold": 0,
        "dashboard_cache_ttl": 60,
        "disabled_features": ["csv_export", "fk_autocomplete"],
    }
    parsed, issues = parse_settings(raw)
    assert issues == ()
    assert parsed == KoraSettings(
        brand="Mon projet",
        logo="img/logo.svg",
        accent="#10b981",
        dashboard=False,
        command_palette=False,
        estimated_count_threshold=5_000,
        fk_autocomplete_threshold=0,
        dashboard_cache_ttl=60,
        disabled_features=frozenset({"csv_export", "fk_autocomplete"}),
    )


def test_short_hex_colour_is_accepted() -> None:
    parsed, issues = parse_settings({"accent": "#FFF"})
    assert (parsed.accent, issues) == ("#fff", ())


def test_optional_text_accepts_none() -> None:
    assert parse_settings({"brand": None, "logo": None}) == (KoraSettings(), ())


def test_settings_are_immutable() -> None:
    with pytest.raises(AttributeError):
        KoraSettings().dashboard = False  # type: ignore[misc]  # asserting the frozen dataclass rejects writes


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("brand", ""),
        ("brand", 42),
        ("logo", "   "),
        ("accent", "red"),
        ("accent", "#12345"),
        ("accent", "#4f46e5; background: url(x)"),
        ("dashboard", "yes"),
        ("dashboard", 1),
        ("command_palette", None),
        ("estimated_count_threshold", -1),
        ("estimated_count_threshold", True),
        ("estimated_count_threshold", 10.5),
        ("fk_autocomplete_threshold", "500"),
        ("dashboard_cache_ttl", -5),
        ("disabled_features", "csv_export"),
        ("disabled_features", ["csv_export", 3]),
    ],
)
def test_invalid_value_is_reported_and_default_kept(key: str, value: object) -> None:
    parsed, issues = parse_settings({key: value})
    assert parsed == KoraSettings()
    assert len(issues) == 1
    assert issues[0].level == "error"
    assert issues[0].key == key
    assert repr(key) in issues[0].message


def test_unknown_key_is_a_warning_and_other_keys_still_apply() -> None:
    parsed, issues = parse_settings({"brand": "Shop", "colour": "#000"})
    assert parsed.brand == "Shop"
    assert [(i.level, i.key) for i in issues] == [("warning", "colour")]


def test_non_string_key_is_reported_as_unknown() -> None:
    _, issues = parse_settings({1: True})
    assert [(i.level, i.key) for i in issues] == [("warning", "1")]


@pytest.mark.parametrize("raw", [[], "brand", 3, ("brand", "x")])
def test_non_mapping_is_an_error(raw: object) -> None:
    parsed, issues = parse_settings(raw)
    assert parsed == KoraSettings()
    assert [i.level for i in issues] == ["error"]


def test_get_settings_reads_django_settings_and_follows_overrides() -> None:
    assert get_settings() == KoraSettings()
    with override_settings(KORA={"brand": "Shop", "nope": 1}):
        assert get_settings().brand == "Shop"
        assert [i.key for i in get_setting_issues()] == ["nope"]
    assert get_settings() == KoraSettings()


def test_get_settings_is_cached() -> None:
    assert get_settings() is get_settings()


def test_other_setting_changes_keep_the_cache() -> None:
    before = get_settings()
    with override_settings(TIME_ZONE="Africa/Abidjan"):
        assert get_settings() is before
