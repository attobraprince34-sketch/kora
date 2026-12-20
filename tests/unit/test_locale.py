"""Translation catalogs: complete, consistent placeholders, compiled ``.mo`` up to date."""

import ast
import gettext
import re
from pathlib import Path

import pytest
from django.test import override_settings
from django.utils import translation

import kora

LOCALE = Path(kora.__file__).parent / "locale"
LANGUAGES = ["en", "fr", "es", "pt", "de"]
TRANSLATED = [language for language in LANGUAGES if language != "en"]
PLACEHOLDER = re.compile(r"%\(\w+\)s")

Key = str | tuple[str, int]


def parse_po(path: Path) -> tuple[dict[Key, str], set[str]]:
    """Return ``{msgid or (msgid, n): msgstr}`` and the fuzzy msgids of a ``.po`` file."""
    entries: dict[Key, str] = {}
    fuzzy: set[str] = set()
    for block in path.read_text(encoding="utf-8").split("\n\n"):
        fields: dict[str, str] = {}
        current = ""
        for line in block.splitlines():
            if line.startswith("#,") and "fuzzy" in line:
                fields["#fuzzy"] = ""
            elif line.startswith('"'):
                fields[current] += ast.literal_eval(line)
            elif line and not line.startswith("#"):
                current, _, value = line.partition(" ")
                fields[current] = ast.literal_eval(value)
        if "msgid" not in fields:
            continue
        msgid = fields["msgid"]
        if "#fuzzy" in fields:
            fuzzy.add(msgid)
        if "msgid_plural" in fields:
            for name, value in fields.items():
                if match := re.fullmatch(r"msgstr\[(\d)\]", name):
                    entries[msgid, int(match.group(1))] = value
        else:
            entries[msgid] = fields["msgstr"]
    return entries, fuzzy


def _po(language: str) -> Path:
    return LOCALE / language / "LC_MESSAGES" / "django.po"


@pytest.mark.parametrize("language", LANGUAGES)
def test_compiled_catalog_matches_its_source(language: str) -> None:
    entries, fuzzy = parse_po(_po(language))
    assert not fuzzy, f"fuzzy entries in {language}: {sorted(fuzzy)}"
    with (LOCALE / language / "LC_MESSAGES" / "django.mo").open("rb") as mo:
        compiled = gettext.GNUTranslations(mo)._catalog  # type: ignore[attr-defined]  # documented in CPython's gettext source only
    compiled.pop("")  # header: compilemessages drops POT-Creation-Date
    translated = {key: value for key, value in entries.items() if value and key != ""}
    assert compiled == translated, f"{language} .mo is stale: run `nox -s i18n`"


@pytest.mark.parametrize("language", TRANSLATED)
def test_catalog_is_complete_with_the_same_placeholders(language: str) -> None:
    entries, _ = parse_po(_po(language))
    assert len(entries) > 40
    for key, value in entries.items():
        if key == "":
            continue
        msgid = key if isinstance(key, str) else key[0]
        assert value, f"untranslated: {msgid!r}"
        assert sorted(PLACEHOLDER.findall(value)) == sorted(PLACEHOLDER.findall(msgid)), msgid


def test_english_catalog_keeps_the_source_strings() -> None:
    entries, _ = parse_po(_po("en"))
    assert [key for key, value in entries.items() if value and key != ""] == []


@override_settings(LANGUAGE_CODE="fr")
def test_kora_strings_are_translated_at_runtime() -> None:
    with translation.override("fr"):
        assert translation.gettext("Command palette") == "Palette de commandes"
        assert translation.ngettext("%(days)s day", "%(days)s days", 30) == "%(days)s jours"
        assert translation.ngettext("%(days)s day", "%(days)s days", 1) == "%(days)s jour"


@pytest.mark.parametrize(
    ("language", "palette", "one_day", "days"),
    [
        ("es", "Paleta de comandos", "%(days)s día", "%(days)s días"),
        ("pt", "Paleta de comandos", "%(days)s dia", "%(days)s dias"),
        ("de", "Befehlspalette", "%(days)s Tag", "%(days)s Tage"),
    ],
)
def test_new_languages_are_translated_at_runtime(
    language: str, palette: str, one_day: str, days: str
) -> None:
    with translation.override(language):
        assert translation.gettext("Command palette") == palette
        assert translation.ngettext("%(days)s day", "%(days)s days", 1) == one_day
        assert translation.ngettext("%(days)s day", "%(days)s days", 30) == days


def test_brazilian_portuguese_falls_back_to_portuguese() -> None:
    with translation.override("pt-br"):
        assert translation.gettext("Command palette") == "Paleta de comandos"
