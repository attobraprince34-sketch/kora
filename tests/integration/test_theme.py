"""Kora's theme on admin pages, and stock rendering everywhere else."""

import json
import re
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

import pytest
from django.contrib.auth.models import User
from django.test import Client, override_settings

from kora import bootstrap, paginator
from kora.augment.features import estimated_count
from tests.conftest import grant
from tests.testapp.models import Category

KORA_CSS = "/static/kora/kora.css"


class _Tags(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.tags: list[tuple[str, dict[str, str | None]]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.tags.append((tag, dict(attrs)))


def _tags(html: str) -> list[tuple[str, dict[str, str | None]]]:
    parser = _Tags()
    parser.feed(html)
    return parser.tags


def _get(client: Client, url: str, user: User | None = None) -> str:
    if user:
        client.force_login(user)
    response = client.get(url)
    assert response.status_code == 200
    return response.content.decode()


def _script(html: str, name: str) -> dict[str, str | None]:
    (attrs,) = [a for t, a in _tags(html) if t == "script" and (a.get("src") or "").endswith(name)]
    return attrs


@pytest.mark.parametrize(
    "url",
    [
        "/admin/",
        "/admin/testapp/customer/",
        "/admin/testapp/customer/add/",
        "/admin/password_change/",
    ],
)
def test_kora_shell_on_admin_pages(client: Client, superuser: User, url: str) -> None:
    html = _get(client, url, superuser)
    assert KORA_CSS in html
    assert "defer" not in _script(html, "kora-theme.js")  # blocking: no theme flash
    assert "defer" in _script(html, "kora.js")
    assert re.search(r'<body class="[^"]*\bkora\b', html)
    assert 'id="kora-sidebar"' in html
    assert 'class="kora-topbar"' in html
    assert "nonce=" not in html  # no CSP configured: no nonce attribute


def test_sidebar_marks_the_current_page(client: Client, superuser: User) -> None:
    html = _get(client, "/admin/testapp/customer/", superuser)
    current = [a for t, a in _tags(html) if t == "a" and a.get("aria-current") == "page"]
    assert [a["href"] for a in current] == ["/admin/testapp/customer/"]


def test_sidebar_only_lists_permitted_models(client: Client, staff_user: User) -> None:
    html = _get(client, "/admin/", grant(staff_user, "view_customer"))
    assert "/admin/testapp/customer/" in html
    assert "/admin/testapp/order/" not in html


def test_login_page(client: Client) -> None:
    html = _get(client, "/admin/login/")
    assert KORA_CSS in html
    assert 'id="kora-sidebar"' not in html
    assert "theme-toggle" in html


@override_settings(KORA={"brand": "Acme <Shop>", "accent": "#facc15"})
def test_settings_drive_brand_and_accent(client: Client, superuser: User) -> None:
    html = _get(client, "/admin/", superuser)
    assert "Acme &lt;Shop&gt;" in html  # escaped
    (meta,) = [a for t, a in _tags(html) if t == "meta" and a.get("name") == "kora-design"]
    tokens = json.loads(meta["content"] or "")
    assert tokens["dark"]["accent"] == "#facc15"
    assert tokens["dark"]["accent-text"] == "#facc15"
    # Too light on a light page: darkened just enough (3:1 as a fill, 4.5:1 as text).
    assert tokens["light"]["accent"] == "#a2850e"
    assert tokens["light"]["accent-fg"] == "#000000"
    assert tokens["light"]["accent-text"] == "#7a640a"


def test_default_brand_is_the_site_header(client: Client, superuser: User) -> None:
    assert "Django administration" in _get(client, "/admin/", superuser)


@pytest.mark.parametrize(
    "url", ["/admin/", "/admin/testapp/customer/", "/admin/testapp/shipment/add/", "/admin/login/"]
)
def test_no_inline_scripts_or_styles(client: Client, superuser: User, url: str) -> None:
    html = _get(client, url, None if url.endswith("login/") else superuser)
    for tag, attrs in _tags(html):
        if tag == "script":
            assert attrs.get("src") or attrs.get("type") == "application/json", attrs
        if tag == "style":
            pytest.fail("inline <style> element")
        if "style" in attrs and _is_kora_element(attrs):
            pytest.fail(f"inline style on a Kora element: {tag} {attrs}")


def _is_kora_element(attrs: dict[str, str | None]) -> bool:
    return any("kora" in (value or "") for value in attrs.values())


def test_second_admin_site_is_stock(client: Client, superuser: User) -> None:
    html = _get(client, "/other-admin/testapp/customer/", superuser)
    assert KORA_CSS not in html
    assert "kora-sidebar" not in html
    assert 'id="nav-sidebar"' in html  # Django's own sidebar


def test_theme_context_failure_gives_stock_admin(
    client: Client,
    superuser: User,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    def explode(*args: object) -> dict[str, object]:
        raise RuntimeError("boom")

    monkeypatch.setattr(bootstrap, "build_ui_context", explode)
    html = _get(client, "/admin/testapp/customer/", superuser)
    assert KORA_CSS not in html
    assert 'id="nav-sidebar"' in html
    assert "could not build its theme context" in caplog.text


def test_project_base_site_override_keeps_kora_shell(
    client: Client, superuser: User, tmp_path: Path, settings: Any
) -> None:
    (tmp_path / "admin").mkdir()
    (tmp_path / "admin" / "base_site.html").write_text(
        '{% extends "admin/base.html" %}'
        '{% block branding %}<h1 id="site-name">ACME HQ</h1>{% endblock %}',
        encoding="utf-8",
    )
    settings.TEMPLATES = [{**settings.TEMPLATES[0], "DIRS": [str(tmp_path)]}]
    html = _get(client, "/admin/testapp/customer/", superuser)
    assert "ACME HQ" in html
    assert KORA_CSS in html
    assert 'id="kora-sidebar"' in html


def test_estimated_count_badge(
    client: Client, superuser: User, monkeypatch: pytest.MonkeyPatch
) -> None:
    Category.objects.create(name="Books", slug="books")
    assert "≈" not in _get(client, "/admin/testapp/category/", superuser)
    monkeypatch.setattr(paginator, "estimate_rows", lambda model, using: 1_000_000)
    monkeypatch.setattr(estimated_count, "estimate_rows", lambda model, using: 1_000_000)
    assert "kora-badge" in _get(client, "/admin/testapp/category/", superuser)


def test_kora_tags_carry_the_csp_nonce(client: Client, superuser: User, settings: Any) -> None:
    csp = pytest.importorskip(
        "django.utils.csp", reason="built-in CSP support exists since Django 6.0"
    )
    CSP = csp.CSP  # noqa: N806 - keeps Django's documented name for readability

    settings.MIDDLEWARE = [
        *settings.MIDDLEWARE,
        "django.middleware.csp.ContentSecurityPolicyMiddleware",
    ]
    settings.SECURE_CSP = {"script-src": [CSP.SELF, CSP.NONCE], "style-src": [CSP.SELF, CSP.NONCE]}
    options = settings.TEMPLATES[0]["OPTIONS"]
    processors = [*options["context_processors"], "django.template.context_processors.csp"]
    settings.TEMPLATES = [
        {**settings.TEMPLATES[0], "OPTIONS": {**options, "context_processors": processors}}
    ]
    client.force_login(superuser)
    response = client.get("/admin/")
    nonce = re.search(r"'nonce-([^']+)'", response["Content-Security-Policy"])
    assert nonce
    html = response.content.decode()
    for name in ["kora-theme.js", "kora.js"]:
        assert _script(html, name)["nonce"] == nonce.group(1)
