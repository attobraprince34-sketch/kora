"""Fixtures of the end-to-end tests: a browser, a logged-in page and demo data.

These tests need a browser and an on-disk database (the live server answers from
several threads): they run in ``nox -s e2e``, which sets ``KORA_E2E=1``, and are
skipped elsewhere (see ``test_smoke.py``).
"""

from __future__ import annotations

import os
from datetime import timedelta
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest
from django.utils import timezone
from tests.testapp.models import Category, Customer, Order, Product

if TYPE_CHECKING:
    from collections.abc import Iterator

    from django.contrib.auth.models import User
    from playwright.sync_api import Browser, Page

ENABLED = os.environ.get("KORA_E2E") == "1"
SKIP_REASON = "end-to-end tests need a browser and an on-disk database: run `nox -s e2e`"

if ENABLED:
    # Playwright's sync API runs an event loop in the main thread; the test body (not
    # the live server) touches the ORM synchronously around it, which is safe here.
    os.environ.setdefault("DJANGO_ALLOW_ASYNC_UNSAFE", "true")

IGNORED_PATHS = ("/favicon.ico",)


@pytest.fixture(scope="session")
def browser() -> Iterator[Browser]:
    from playwright.sync_api import sync_playwright  # noqa: PLC0415 - only in the e2e session

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel=os.environ.get("KORA_E2E_CHANNEL") or None)
        yield browser
        browser.close()


@pytest.fixture
def problems() -> list[str]:
    """JavaScript and HTTP errors seen by :func:`page`; a test expecting some clears it."""
    return []


@pytest.fixture
def page(browser: Browser, live_server: object, problems: list[str]) -> Iterator[Page]:
    """A fresh browser context; fails the test on any JavaScript or HTTP error."""
    context = browser.new_context(viewport={"width": 1280, "height": 800}, accept_downloads=True)
    page = context.new_page()
    page.set_default_timeout(10_000)
    page.on("pageerror", lambda error: problems.append(f"page error: {error}"))
    page.on(
        "response",
        lambda response: (
            problems.append(f"HTTP {response.status} {response.url}")
            if response.status >= 400 and not response.url.endswith(IGNORED_PATHS)
            else None
        ),
    )
    yield page
    context.close()
    assert problems == [], problems


@pytest.fixture
def demo_data(superuser: User) -> None:
    books = Category.objects.create(name="Books", slug="books")
    games = Category.objects.create(name="Games", slug="games")
    for index in range(12):
        Product.objects.create(
            name=f"Product {index}",
            sku=f"sku-{index}",
            category=books if index % 3 else games,
            price=Decimal("9.90") + index,
            status="published" if index % 2 else "draft",
        )
    now = timezone.now()
    for index, name in enumerate(["Ada", "Adaline", "Grace", "Alan", "Linus"]):
        customer = Customer.objects.create(
            first_name=name, last_name="Tester", email=f"{name.lower()}@example.com"
        )
        Customer.objects.filter(pk=customer.pk).update(created_at=now - timedelta(days=index * 5))
        Order.objects.create(
            customer=customer, placed_at=now - timedelta(days=index), total=10 * index
        )


def login(page: Page, base_url: str, username: str = "root", password: str = "password") -> None:  # noqa: S107 - account of tests/conftest.py
    page.goto(f"{base_url}/admin/login/")
    page.locator("#id_username").fill(username)  # ids: labels are translated
    page.locator("#id_password").fill(password)
    page.locator("#login-form [type=submit]").click()


@pytest.fixture
def admin_page(page: Page, live_server: object, demo_data: None) -> Page:
    login(page, str(live_server))
    page.wait_for_url("**/admin/")
    return page
