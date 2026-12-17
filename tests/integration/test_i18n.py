"""Kora's pages in French: templates, JSON strings and generated labels."""

import json
import re
from typing import Any

import pytest
from django.contrib.auth.models import User
from django.test import Client, override_settings

from tests.testapp.models import Category

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("_french")]


@pytest.fixture
def _french() -> Any:
    with override_settings(LANGUAGE_CODE="fr"):
        yield


def _json(html: str, element_id: str) -> Any:
    match = re.search(rf'<script id="{element_id}" type="application/json">(.*?)</script>', html)
    assert match, element_id
    return json.loads(match.group(1))


def test_index_is_in_french(client: Client, superuser: User) -> None:
    client.force_login(superuser)
    html = client.get("/admin/").content.decode()
    french = ["Vue d’ensemble", "Rechercher…", "Barre latérale", "30 jours", "Chargement…"]  # noqa: RUF001 - French apostrophe
    for text in french:
        assert text in html
    assert '<meta name="kora-close-label" content="Fermer">' in html
    assert _json(html, "kora-dashboard-strings")["retry"] == "Réessayer"
    palette = _json(html, "kora-palette-data")
    assert palette["strings"]["count"] == "Résultats : %(count)s"
    assert palette["items"][0]["label"] == "Accueil"
    assert any(item["label"].startswith("Ajouter ") for item in palette["items"])


def test_change_list_action_is_in_french(client: Client, superuser: User) -> None:
    Category.objects.create(name="Livres", slug="livres")
    client.force_login(superuser)
    html = client.get("/admin/testapp/category/").content.decode()
    assert "Exporter les categories sélectionnés en CSV" in html


def test_widget_payload_is_in_french(client: Client, superuser: User) -> None:
    client.force_login(superuser)
    payload = client.get("/admin/kora/widget/activity/").json()
    assert payload["title"] == "Activité récente"
