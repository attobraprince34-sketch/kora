"""Smoke tests in a real browser: login, dashboard, palette, theme, list, form."""

import csv
import io
import re
import zipfile
from datetime import timedelta
from pathlib import Path

import pytest
from django.test import override_settings
from django.utils import timezone
from PIL import Image
from tests.e2e.conftest import ENABLED, SKIP_REASON, login
from tests.testapp.admin import CustomerAdmin
from tests.testapp.models import Brand

from kora.filters import DateRangeListFilter

if not ENABLED:
    pytest.skip(SKIP_REASON, allow_module_level=True)

from playwright.sync_api import Page, Route, expect

pytestmark = pytest.mark.django_db(transaction=True)

WIDGETS = "[data-kora-widget]"


def test_login_page_and_failed_login(page: Page, live_server: object, superuser: object) -> None:
    login(page, str(live_server), password="wrong")  # noqa: S106 - a wrong password on purpose
    expect(page.locator("body.kora")).to_be_visible()
    expect(page.locator(".errornote")).to_be_visible()
    login(page, str(live_server))
    expect(page.get_by_role("heading", name=re.compile("^Hello"))).to_be_visible()


def test_dashboard_widgets_load_and_follow_the_range(admin_page: Page) -> None:
    widgets = admin_page.locator(WIDGETS)
    assert widgets.count() >= 4
    expect(admin_page.locator(f'{WIDGETS}[aria-busy="true"]')).to_have_count(0)
    expect(admin_page.locator(".kora-widget-error")).to_have_count(0)
    expect(admin_page.locator(".kora-widget--timeseries .kora-columns").first).to_be_visible()

    seven = admin_page.get_by_role("button", name="7 days")
    seven.click()
    expect(seven).to_have_attribute("aria-pressed", "true")
    expect(admin_page.locator(f'{WIDGETS}[aria-busy="true"]')).to_have_count(0)

    toggle = admin_page.locator(".kora-widget--timeseries").get_by_role(
        "button", name="Show as a table"
    )
    toggle.focus()  # visually hidden until focused: the table is a keyboard affordance
    expect(toggle).to_be_visible()
    toggle.press("Enter")
    expect(admin_page.locator(".kora-widget--timeseries table")).to_be_visible()
    admin_page.reload()
    expect(admin_page.get_by_role("button", name="7 days")).to_have_attribute(
        "aria-pressed", "true"
    )


def test_widget_error_state_and_retry(admin_page: Page, problems: list[str]) -> None:
    def fail(route: Route) -> None:
        route.fulfill(status=503, body="{}", content_type="application/json")

    admin_page.route("**/admin/kora/widget/**", fail)
    admin_page.reload()
    errors = admin_page.locator(".kora-widget-error[role=alert]")
    expect(errors.first).to_contain_text("This widget could not be loaded.")
    admin_page.unroute("**/admin/kora/widget/**")
    problems.clear()  # the 503s were expected
    count = errors.count()
    errors.first.get_by_role("button", name="Retry").click()
    expect(errors).to_have_count(count - 1)


def test_command_palette_keyboard_flow(admin_page: Page) -> None:
    dialog = admin_page.get_by_role("dialog", name="Command palette")
    admin_page.keyboard.press("Control+k")
    expect(dialog).to_be_visible()
    combobox = admin_page.get_by_role("combobox")
    expect(combobox).to_be_focused()

    admin_page.keyboard.type("custo")
    expect(admin_page.get_by_role("option", name=re.compile("^Customers"))).to_be_visible()
    admin_page.keyboard.press("Escape")
    expect(dialog).to_be_hidden()

    trigger = admin_page.get_by_role("button", name="Search…")
    trigger.click()
    expect(dialog).to_be_visible()
    admin_page.keyboard.type("grace")
    option = admin_page.get_by_role("option", name=re.compile("Grace Tester"))
    expect(option).to_be_visible()
    expect(combobox).to_have_attribute("aria-activedescendant", re.compile(r"\S"))
    admin_page.keyboard.press("Enter")
    admin_page.wait_for_url(re.compile(r"/admin/testapp/customer/\d+/change/$"))


def test_palette_reports_empty_results(admin_page: Page) -> None:
    admin_page.keyboard.press("Control+k")
    admin_page.keyboard.type("zzzz-nothing")
    expect(admin_page.locator("[data-kora-palette-status]")).to_have_text("No results.")


def test_theme_toggle_is_remembered(admin_page: Page) -> None:
    root = admin_page.locator("html")
    toggle = admin_page.locator("button.theme-toggle")
    for _ in range(3):
        if root.get_attribute("data-theme") == "dark":
            break
        toggle.click()
    expect(root).to_have_attribute("data-theme", "dark")
    background = admin_page.evaluate("getComputedStyle(document.body).backgroundColor")
    admin_page.reload()
    expect(root).to_have_attribute("data-theme", "dark")
    assert admin_page.evaluate("getComputedStyle(document.body).backgroundColor") == background
    assert background != "rgb(255, 255, 255)"


def test_change_list_search_and_csv_export(admin_page: Page) -> None:
    admin_page.goto(admin_page.url + "testapp/customer/")
    admin_page.locator("#searchbar").fill("ada")
    admin_page.locator("#searchbar").press("Enter")
    expect(admin_page.locator("#result_list tbody tr")).to_have_count(2)  # Ada, Adaline

    admin_page.locator("#action-toggle").check()
    admin_page.locator("select[name=action]").select_option("kora_export_csv")
    with admin_page.expect_download() as download_info:
        admin_page.locator("button[name=index]").click()
    download = download_info.value
    assert re.fullmatch(r"customer-\d{4}-\d{2}-\d{2}\.csv", download.suggested_filename)
    text = Path(download.path()).read_text(encoding="utf-8-sig")
    header, *rows = csv.reader(io.StringIO(text))
    assert header == ["Customer", "Is vip", "Created at"]
    assert sorted(row[0] for row in rows) == ["Ada Tester", "Adaline Tester"]


def test_add_form_validation_and_success_message(admin_page: Page) -> None:
    admin_page.goto(admin_page.url + "testapp/category/add/")
    admin_page.get_by_role("button", name="Save", exact=True).click()
    expect(admin_page.locator(".errornote")).to_be_visible()

    admin_page.get_by_label("Name").fill("Music")
    admin_page.get_by_label("Slug").fill("music")
    admin_page.get_by_role("button", name="Save", exact=True).click()
    toast = admin_page.locator("ul.messagelist li.success")
    expect(toast).to_contain_text("Music")
    toast.get_by_role("button", name="Close").click()
    expect(toast).to_have_count(0)


def test_mobile_sidebar_opens_and_closes_with_the_keyboard(admin_page: Page) -> None:
    admin_page.set_viewport_size({"width": 390, "height": 800})
    toggle = admin_page.get_by_role("button", name="Toggle navigation")
    expect(toggle).to_have_attribute("aria-expanded", "false")
    toggle.click()
    expect(toggle).to_have_attribute("aria-expanded", "true")
    expect(admin_page.get_by_role("complementary", name="Sidebar")).to_be_in_viewport()
    admin_page.keyboard.press("Escape")
    expect(toggle).to_have_attribute("aria-expanded", "false")
    expect(toggle).to_be_focused()


def test_pages_are_translated(page: Page, live_server: object, demo_data: None) -> None:
    with override_settings(LANGUAGE_CODE="fr"):
        login(page, str(live_server), "root", "password")
        expect(page.get_by_role("heading", name=re.compile("^Bonjour"))).to_be_visible()
        page.wait_for_load_state()  # deferred scripts have run: Ctrl+K is listened to
        page.keyboard.press("Control+k")
        expect(page.get_by_role("dialog", name="Palette de commandes")).to_be_visible()
        page.keyboard.type("zzzz-nothing")
        expect(page.locator("[data-kora-palette-status]")).to_have_text("Aucun résultat.")


def test_doctor_page_from_the_user_menu(admin_page: Page) -> None:
    admin_page.locator(".kora-user-menu__summary").click()
    admin_page.get_by_role("link", name="Kora Doctor").click()
    expect(admin_page.get_by_role("heading", name="Kora Doctor")).to_be_visible()
    expect(admin_page.locator(".kora-doctor-score strong")).to_have_text(re.compile(r"^\d{1,3}$"))


def test_saved_views_on_a_change_list_and_in_the_palette(admin_page: Page) -> None:
    customers = admin_page.url + "testapp/customer/"
    admin_page.goto(customers)
    expect(admin_page.get_by_role("button", name="Save view")).to_be_disabled()
    admin_page.locator("#searchbar").fill("ada")
    admin_page.locator("#searchbar").press("Enter")
    admin_page.get_by_role("button", name="Save view").click()
    admin_page.get_by_role("textbox", name="View name").fill("Ada & co")
    admin_page.get_by_role("textbox", name="View name").press("Enter")
    expect(admin_page.get_by_role("link", name="Ada & co")).to_have_attribute(
        "aria-current", "page"
    )

    admin_page.goto(customers)
    admin_page.get_by_role("link", name="Ada & co").click()
    expect(admin_page.locator("#result_list tbody tr")).to_have_count(2)  # Ada, Adaline

    admin_page.goto(admin_page.url.split("testapp/")[0])
    admin_page.keyboard.press("Control+k")
    admin_page.keyboard.type("co")
    expect(admin_page.get_by_role("option", name=re.compile("Ada & co"))).to_be_visible()
    admin_page.keyboard.press("Escape")

    admin_page.goto(customers)
    admin_page.get_by_role("button", name="Delete the view Ada & co").click()
    expect(admin_page.get_by_role("link", name="Ada & co")).to_have_count(0)


def test_date_range_filter(admin_page: Page, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(CustomerAdmin, "list_filter", (("created_at", DateRangeListFilter),))
    admin_page.goto(admin_page.url + "testapp/customer/")
    expect(admin_page.locator("#result_list tbody tr")).to_have_count(5)
    form = admin_page.locator("[data-kora-date-range]")
    today = timezone.localdate()
    form.get_by_label("From").fill((today - timedelta(days=7)).isoformat())
    form.get_by_role("button", name="Apply").click()
    expect(admin_page.locator("#result_list tbody tr")).to_have_count(2)  # 0 and 5 days old
    assert "created_at__to" not in admin_page.url  # the empty date is left out


def test_related_objects_panel(admin_page: Page) -> None:
    base = admin_page.url
    admin_page.goto(base + "testapp/customer/")
    admin_page.get_by_role("link", name="Ada Tester", exact=True).click()
    panel = admin_page.get_by_role("region", name="Related objects")
    expect(panel).to_be_visible()
    expect(panel.get_by_role("link", name=re.compile(r"^Orders\s*1$"))).to_be_visible()
    panel.get_by_role("link", name=re.compile("^Orders")).click()
    expect(admin_page.locator("#result_list tbody tr")).to_have_count(1)


def test_quick_look_from_a_change_list(admin_page: Page) -> None:
    admin_page.goto(admin_page.url + "testapp/order/")
    first = admin_page.locator("#result_list tbody tr").first
    first.get_by_role("button", name=re.compile("^Quick look at ")).click()
    dialog = admin_page.get_by_role("dialog")
    expect(dialog).to_be_visible()
    expect(dialog.locator("dt", has_text="Customer")).to_be_visible()
    expect(dialog.get_by_role("link", name="Open")).to_have_attribute(
        "href", re.compile(r"/change/$")
    )
    admin_page.keyboard.press("Escape")
    expect(dialog).to_be_hidden()


def test_keyboard_shortcuts(admin_page: Page) -> None:
    home = admin_page.url
    admin_page.keyboard.press("?")
    help_dialog = admin_page.get_by_role("dialog", name="Keyboard shortcuts")
    expect(help_dialog).to_be_visible()
    admin_page.keyboard.press("Escape")
    expect(help_dialog).to_be_hidden()

    admin_page.goto(home + "testapp/customer/")
    admin_page.keyboard.press("j")
    first = admin_page.locator("#result_list tbody tr").first
    expect(first.locator(":focus")).to_have_count(1)
    admin_page.keyboard.press("x")
    expect(first.locator("input.action-select")).to_be_checked()
    admin_page.keyboard.press("o")
    admin_page.wait_for_url(re.compile(r"/admin/testapp/customer/\d+/change/$"))

    admin_page.locator("#id_first_name").fill("Adah")
    admin_page.keyboard.press("Control+s")
    admin_page.wait_for_url(re.compile(r"/change/$"))
    expect(admin_page.locator(".messagelist .success")).to_be_visible()
    expect(admin_page.locator("#id_first_name")).to_have_value("Adah")

    admin_page.locator("body").click()
    admin_page.keyboard.press("g")
    admin_page.keyboard.press("h")
    admin_page.wait_for_url(home)


def test_palette_commands_and_recent_objects(admin_page: Page) -> None:
    home = admin_page.url
    admin_page.goto(home + "testapp/customer/")
    admin_page.get_by_role("link", name="Ada Tester", exact=True).click()
    admin_page.wait_for_url(re.compile(r"/change/$"))
    admin_page.goto(home)

    admin_page.keyboard.press("Control+k")
    expect(admin_page.get_by_role("option", name=re.compile("^Ada Tester"))).to_be_visible()

    root = admin_page.locator("html")
    before = root.get_attribute("data-theme")
    admin_page.keyboard.type("switch the theme")
    admin_page.keyboard.press("Enter")
    expect(admin_page.get_by_role("dialog", name="Command palette")).to_be_hidden()
    expect(root).not_to_have_attribute("data-theme", before or "auto")


def test_excel_export(admin_page: Page) -> None:
    admin_page.goto(admin_page.url + "testapp/customer/?q=ada")
    admin_page.locator("#action-toggle").check()
    admin_page.locator("select[name=action]").select_option("kora_export_xlsx")
    with admin_page.expect_download() as download_info:
        admin_page.locator("button[name=index]").click()
    download = download_info.value
    assert re.fullmatch(r"customer-\d{4}-\d{2}-\d{2}\.xlsx", download.suggested_filename)
    with zipfile.ZipFile(download.path()) as archive:
        sheet = archive.read("xl/worksheets/sheet1.xml").decode()
    assert '<t xml:space="preserve">Customer</t>' in sheet
    assert sheet.count("Tester</t>") == 2  # Ada, Adaline
    assert 't="b"' in sheet  # "Is vip" stays a boolean


# The live server serves static files only: point the image at one of Kora's.
@override_settings(MEDIA_URL="/static/kora/")
def test_thumbnail_column_and_quick_look(admin_page: Page) -> None:
    Brand.objects.create(name="Acme", logo="icons.svg")
    admin_page.goto(admin_page.url + "testapp/brand/")
    row = admin_page.locator("#result_list tbody tr").first
    thumbnail = row.locator("img.kora-thumb")
    expect(thumbnail).to_have_attribute("src", "/static/kora/icons.svg")
    box = thumbnail.bounding_box()
    assert box is not None
    assert (box["width"], box["height"]) == pytest.approx((40, 40), abs=0.5)  # sub-pixel layout
    # The eye button names the object and sits next to its name, not under the image.
    button = row.get_by_role("button", name="Quick look at Acme")
    expect(button).to_have_count(1)
    expect(row.locator(".field-__str__ .kora-peek-button")).to_have_count(1)
    button.click()
    dialog = admin_page.get_by_role("dialog")
    expect(dialog).to_be_visible()
    expect(dialog.locator("img.kora-peek__image")).to_have_attribute(
        "src", "/static/kora/icons.svg"
    )


def test_image_preview_on_the_form(admin_page: Page) -> None:
    admin_page.goto(admin_page.url + "testapp/brand/add/")
    preview = admin_page.locator(".field-logo .kora-image-preview")
    expect(preview).to_be_hidden()
    png = io.BytesIO()
    Image.new("RGB", (30, 20), "#2f5bea").save(png, "PNG")
    logo = admin_page.locator("input[name=logo]")
    logo.set_input_files({"name": "acme.png", "mimeType": "image/png", "buffer": png.getvalue()})
    expect(preview).to_be_visible()
    expect(preview).to_have_attribute("src", re.compile(r"^blob:"))
    # Not an image: no preview, and Django's validation still answers on save.
    logo.set_input_files({"name": "notes.txt", "mimeType": "text/plain", "buffer": b"hello"})
    expect(preview).to_be_hidden()
    # A row added to the inline later is previewed too (event delegation).
    admin_page.locator(".add-row a").click()
    row = admin_page.locator("input[name=photos-1-image]")
    row.set_input_files({"name": "shop.png", "mimeType": "image/png", "buffer": png.getvalue()})
    expect(admin_page.locator(".field-image .kora-image-preview").nth(1)).to_be_visible()
