"""8. Improvements (docs/IMPROVEMENTS.md): quick stock buttons, back-in-stock alert, CSV upload,
phone layout, text size, offline page, install manifest, delete account."""
import re

import pytest
from playwright.sync_api import expect

from helpers import PASSWORD, login, make_customer, make_pharmacy, make_stock, medicine_id

PHONE = {"viewport": {"width": 375, "height": 812}, "is_mobile": True, "has_touch": True}


def test_quick_stock_buttons_send_back_in_stock_alert(page, new_context):
    """Items 16 + 20: a customer turns on an alert; the owner's +1 button sends it."""
    from inventory.models import Inventory
    pharmacy = make_pharmacy()
    inv = make_stock(pharmacy, "Lantus Solostar", 0)  # out of stock everywhere in the seed data

    customer = make_customer()
    cpage = new_context().new_page()
    login(cpage, customer.username)
    cpage.goto(f"/medicines/{medicine_id('Lantus Solostar')}/")
    cpage.get_by_role("button", name=re.compile("Notify me when back in stock")).click()
    cpage.wait_for_load_state()
    expect(cpage.get_by_role("button", name=re.compile("Cancel alert"))).to_be_visible()

    login(page, pharmacy.owner.username)
    page.goto("/inventory/?q=Lantus")
    row = page.locator("tbody tr", has_text="Lantus Solostar")
    row.get_by_role("button", name="Add one unit of Lantus Solostar").click()
    page.wait_for_load_state()
    assert "q=Lantus" in page.url  # filters kept
    inv.refresh_from_db()
    assert inv.quantity == 1

    row = page.locator("tbody tr", has_text="Lantus Solostar")
    row.get_by_role("button", name="Out of stock").click()
    page.wait_for_load_state()
    assert Inventory.objects.get(pk=inv.pk).quantity == 0

    cpage.goto("/accounts/notifications/")
    expect(cpage.get_by_text(re.compile("Lantus Solostar is back in stock")).first).to_be_visible()


def test_csv_upload_all_or_nothing(page):
    """Item 22: a good file imports every row; a file with one bad row imports nothing."""
    from inventory.models import Inventory
    pharmacy = make_pharmacy()
    login(page, pharmacy.owner.username)
    page.goto("/inventory/upload/")

    bad = b"medicine_name,strength,quantity,price\nDolo 650,650mg,40,32\nNo Such Medicine,1mg,5,\n"
    page.locator("input[type=file]").set_input_files(
        {"name": "bad.csv", "mimeType": "text/csv", "buffer": bad})
    page.get_by_role("button", name=re.compile("Upload and import")).click()
    page.wait_for_load_state()
    expect(page.get_by_text(re.compile(r"Row 3"))).to_be_visible()
    assert Inventory.objects.filter(pharmacy=pharmacy).count() == 0

    good = (b"medicine_name,strength,quantity,price\nDolo 650,650mg,40,32\n"
            b"Electral ORS Powder,21.8g sachet,5,\n")
    page.locator("input[type=file]").set_input_files(
        {"name": "good.csv", "mimeType": "text/csv", "buffer": good})
    page.get_by_role("button", name=re.compile("Upload and import")).click()
    page.wait_for_load_state()
    expect(page.locator(".alert-success.alert-dismissible")).to_contain_text("Imported 2 rows")
    assert Inventory.objects.filter(pharmacy=pharmacy).count() == 2


def test_phone_layout_cards_and_folding_filters(new_context):
    """Item 6: at 375px tables become labelled cards and the search filters fold away."""
    page = new_context(**PHONE).new_page()
    page.goto("/medicines/search/?q=Dolo")
    filters = page.locator("#filters")
    expect(filters).to_be_hidden()
    page.get_by_role("button", name=re.compile("Search & filters")).click()
    expect(filters).to_be_visible()

    pharmacy = make_pharmacy()
    make_stock(pharmacy, "Dolo 650", 20)
    login(page, pharmacy.owner.username)
    page.goto("/inventory/")
    expect(page.locator("table.table-cards thead")).to_be_hidden()
    cell = page.locator("table.table-cards tbody td[data-label]").first
    label = cell.get_attribute("data-label")
    before = cell.evaluate("td => getComputedStyle(td, '::before').content")
    assert label and label in before
    sw, iw = page.evaluate("[document.documentElement.scrollWidth, window.innerWidth]")
    assert sw <= iw + 1, f"horizontal overflow {sw} > {iw}"
    box = page.get_by_role("button", name="Add one unit of Dolo 650").bounding_box()
    assert box and box["height"] >= 40  # big enough for a thumb


def test_text_size_button_is_remembered(new_context):
    """Item 10: A+ makes the text larger and the choice survives a reload."""
    page = new_context(**PHONE).new_page()
    page.goto("/")
    size = page.evaluate("parseFloat(getComputedStyle(document.documentElement).fontSize)")
    page.locator(".js-text-size-toggle").first.click()
    expect(page.locator("html")).to_have_class(re.compile("large-text"))
    page.reload()
    expect(page.locator("html")).to_have_class(re.compile("large-text"))
    assert page.evaluate("parseFloat(getComputedStyle(document.documentElement).fontSize)") > size


def test_offline_page_and_manifest(page, context, monitor):
    """Items 7 + 9: the app can be installed, and without internet the offline page is shown."""
    page.goto("/")
    manifest = page.request.get("/manifest.webmanifest").json()
    assert manifest["display"] == "standalone"
    for icon in manifest["icons"]:
        assert page.request.get(icon["src"]).status == 200
    assert any(i["sizes"] == "512x512" for i in manifest["icons"])

    page.evaluate("navigator.serviceWorker.ready.then(() => true)")
    page.reload()  # now the service worker controls the page
    page.wait_for_function("() => navigator.serviceWorker.controller !== null")

    monitor.allow(url=r"/medicines/search/")  # the network request fails on purpose
    context.set_offline(True)
    try:
        page.goto("/medicines/search/?q=Dolo")
        expect(page.get_by_role("heading", name="You are offline")).to_be_visible()
    finally:
        context.set_offline(False)


def test_privacy_page_and_delete_account(page):
    """Item 31: privacy page in the footer; a customer deletes the account with the password."""
    from accounts.models import User
    customer = make_customer()
    page.goto("/")
    page.locator("footer").get_by_role("link", name="Privacy").click()
    page.wait_for_url(re.compile(r"/privacy/"))

    login(page, customer.username)
    page.goto("/accounts/profile/")
    page.get_by_role("link", name=re.compile("Delete my account")).click()
    page.wait_for_url(re.compile(r"/accounts/delete/"))
    page.locator("#id_password").fill(PASSWORD)
    page.locator("main form button[type=submit]").click()
    page.wait_for_load_state()
    expect(page.get_by_text("Your account and your data were deleted.")).to_be_visible()
    assert not User.objects.filter(pk=customer.pk).exists()


MENU_OUTSIDE = """() => {
  const width = document.documentElement.clientWidth;
  return [...document.querySelectorAll('nav.navbar a, nav.navbar button, nav.navbar .badge')]
    .filter(e => !e.closest('.dropdown-menu') && e.getBoundingClientRect().width > 0)
    .filter(e => e.getBoundingClientRect().right > width + 1 || e.getBoundingClientRect().left < -1)
    .map(e => (e.innerText || e.title).trim());
}"""


@pytest.mark.parametrize("role", ["visitor", "customer", "owner", "admin"])
def test_menu_is_never_cut_off(new_context, role):
    """Every menu item is inside the window from 320 to 1440 px, also with the larger text."""
    from requests_app.models import Notification
    page = new_context(viewport={"width": 1280, "height": 900}).new_page()
    if role == "admin":
        login(page, "admin", "admin123")
    elif role != "visitor":
        user = make_customer() if role == "customer" else make_pharmacy().owner
        user.username = f"{user.username}_with_a_very_long_name"
        user.save()
        Notification.objects.create(user=user, message="Shows the red counter")
        login(page, user.username, PASSWORD)
    problems = []
    for text_size in ("normal", "large"):
        page.goto("/privacy/")
        if text_size == "large":
            page.locator(".js-text-size-toggle").click()
        # Measure the final layout, not the 0.2 s animation after a resize.
        page.add_style_tag(content="nav.navbar * { transition: none !important; }")
        for width in (320, 360, 375, 414, 576, 768, 991, 992, 1100, 1199, 1200, 1280, 1366, 1399, 1400, 1440):
            page.set_viewport_size({"width": width, "height": 900})
            if page.locator(".navbar-toggler").is_visible():
                page.evaluate("document.getElementById('navbarMain').classList.add('show')")
            expect(page.locator("#navbarMain").get_by_role("link", name="Nearby Pharmacies")).to_be_visible()
            problems += [f"{text_size} {width}px: {item}" for item in page.evaluate(MENU_OUTSIDE)]
    assert not problems, "\n".join(problems)
