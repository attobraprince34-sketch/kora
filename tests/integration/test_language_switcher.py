"""The user menu's language switcher and the ``kora_language`` view."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from django.conf import settings
from django.test import Client, override_settings

if TYPE_CHECKING:
    from django.contrib.auth.models import User

URL = "/admin/kora/language/"
LOCALE = "django.middleware.locale.LocaleMiddleware"
WITH_LOCALE = [*settings.MIDDLEWARE[:2], LOCALE, *settings.MIDDLEWARE[2:]]
TWO_LANGUAGES = [("en", "English"), ("fr", "French")]


def choices(html: str) -> list[tuple[str, str, str]]:
    """``(code, pressed, label)`` of each language button."""
    return re.findall(
        r'<button type="submit" name="language" value="([^"]+)" lang="[^"]+" '
        r'aria-pressed="(true|false)">([^<]+)</button>',
        html,
    )


def page(client: Client, user: User, language: str = "en") -> str:
    client.force_login(user)
    return client.get("/admin/", headers={"accept-language": language}).content.decode()


@override_settings(MIDDLEWARE=WITH_LOCALE, LANGUAGES=TWO_LANGUAGES)
def test_the_user_menu_lists_the_project_languages(client: Client, superuser: User) -> None:
    html = page(client, superuser)
    assert f'action="{URL}"' in html
    assert choices(html) == [("en", "true", "English"), ("fr", "false", "Français")]
    french = page(client, superuser, "fr")
    assert choices(french) == [("en", "false", "English"), ("fr", "true", "Français")]
    assert "Langue" in french


@override_settings(MIDDLEWARE=WITH_LOCALE, LANGUAGES=[("en", "English"), ("xx", "Custom")])
def test_unknown_languages_keep_their_label(client: Client, superuser: User) -> None:
    assert choices(page(client, superuser))[1] == ("xx", "false", "Custom")


@override_settings(LANGUAGES=TWO_LANGUAGES)
def test_hidden_without_locale_middleware(client: Client, superuser: User) -> None:
    assert choices(page(client, superuser)) == []


@override_settings(MIDDLEWARE=WITH_LOCALE)
def test_hidden_with_django_default_languages(client: Client, superuser: User) -> None:
    assert choices(page(client, superuser)) == []


@override_settings(MIDDLEWARE=WITH_LOCALE, LANGUAGES=[("en", "English")])
def test_hidden_with_a_single_language(client: Client, superuser: User) -> None:
    assert choices(page(client, superuser)) == []


@override_settings(
    MIDDLEWARE=WITH_LOCALE, LANGUAGES=TWO_LANGUAGES, KORA={"language_switcher": False}
)
def test_the_setting_turns_it_off(client: Client, superuser: User) -> None:
    assert choices(page(client, superuser)) == []


@override_settings(MIDDLEWARE=WITH_LOCALE, LANGUAGES=TWO_LANGUAGES)
def test_choosing_a_language_sets_the_cookie_and_comes_back(
    client: Client, staff_user: User
) -> None:
    client.force_login(staff_user)
    response = client.post(URL, {"language": "fr", "next": "/admin/testapp/"})
    assert response.status_code == 302
    assert response["Location"] == "/admin/testapp/"
    assert response.cookies[settings.LANGUAGE_COOKIE_NAME].value == "fr"
    assert "Déconnexion" in client.get("/admin/").content.decode()


@override_settings(MIDDLEWARE=WITH_LOCALE, LANGUAGES=TWO_LANGUAGES)
def test_never_redirects_to_another_site(client: Client, staff_user: User) -> None:
    client.force_login(staff_user)
    response = client.post(URL, {"language": "fr", "next": "https://evil.example/"})
    assert response.status_code == 302
    assert "evil.example" not in response["Location"]


@override_settings(MIDDLEWARE=WITH_LOCALE, LANGUAGES=TWO_LANGUAGES)
def test_anonymous_users_are_sent_to_the_login_page(client: Client) -> None:
    response = client.post(URL, {"language": "fr", "next": "/admin/"})
    assert response.status_code == 302
    assert response["Location"].startswith("/admin/login/")
    assert settings.LANGUAGE_COOKIE_NAME not in response.cookies


@override_settings(MIDDLEWARE=WITH_LOCALE, LANGUAGES=TWO_LANGUAGES)
def test_csrf_is_enforced(superuser: User) -> None:
    client = Client(enforce_csrf_checks=True)
    client.force_login(superuser)
    assert client.post(URL, {"language": "fr"}).status_code == 403
