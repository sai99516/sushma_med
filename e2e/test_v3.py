"""9. v3 features in a real browser: home delivery with a prescription photo, "Closed today" and
the "Open now" filter, favourites, WhatsApp share and "Report wrong stock"."""
import io
import re
from datetime import time

from playwright.sync_api import expect

from helpers import login, make_customer, make_pharmacy, make_stock, medicine_id


def _photo_bytes():
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (800, 600), (240, 240, 240)).save(buf, format="JPEG")
    return buf.getvalue()


def test_home_delivery_with_prescription_photo(page, new_context):
    """Features 1, 2 and 10: badge, delivery request with photo, Out for delivery, Delivered."""
    from pharmacies.models import Pharmacy
    from requests_app.models import AvailabilityRequest
    pharmacy = make_pharmacy(lat=17.40, lng=78.45)
    Pharmacy.objects.filter(pk=pharmacy.pk).update(delivers=True, delivery_radius_km=5)
    make_stock(pharmacy, "Telma 40", 30)  # Schedule H: "show the prescription at delivery"

    customer = make_customer()
    cpage = new_context(geolocation={"latitude": 17.41, "longitude": 78.45}, permissions=["geolocation"]).new_page()
    login(cpage, customer.username)
    cpage.goto(f"/pharmacies/{pharmacy.pk}/")
    expect(cpage.locator(".delivery-badge").first).to_contain_text("Home delivery up to 5 km")

    cpage.goto(f"/requests/create/{pharmacy.pk}/{medicine_id('Telma 40')}/")
    cpage.get_by_label(re.compile("Home delivery")).check()
    expect(cpage.locator("#deliveryPrescriptionNote")).to_be_visible()
    cpage.get_by_role("button", name="Use my location").click()
    expect(cpage.locator("#deliveryGeoFeedback")).to_have_text("Location added.")
    cpage.get_by_label("Delivery address").fill("4 Temple Street, near the water tank")
    cpage.get_by_label("Phone for the delivery person").fill("+91 9849011111")
    cpage.get_by_label(re.compile("Prescription photo")).set_input_files(
        {"name": "rx.jpg", "mimeType": "image/jpeg", "buffer": _photo_bytes()})
    cpage.get_by_role("button", name=re.compile("Send Request")).click()
    cpage.wait_for_url(re.compile("/requests/my-requests/"))
    req = AvailabilityRequest.objects.get(customer=customer)
    assert req.is_delivery and req.prescription.size_bytes > 0

    login(page, pharmacy.owner.username)
    page.goto(f"/requests/{req.pk}/respond/")
    expect(page.locator("#deliveryInfo")).to_contain_text("4 Temple Street")
    photo = page.locator("#prescriptionPhoto img")
    expect(photo).to_be_visible()
    assert page.evaluate("img => img.naturalWidth", photo.element_handle()) == 800
    page.get_by_role("button", name=re.compile("Send Response")).click()
    page.wait_for_url(re.compile("/requests/pharmacy-inbox/"))

    page.goto(f"/requests/{req.pk}/")
    page.get_by_role("button", name="Mark out for delivery").click()
    page.get_by_role("button", name="Mark delivered").click()
    expect(page.locator("#deliveryActions button")).to_have_count(0)
    req.refresh_from_db()
    assert req.status == "DELIVERED"

    cpage.goto("/requests/my-requests/?status=DELIVERED")
    expect(cpage.locator("tbody")).to_contain_text("Delivered")


def test_closed_today_and_open_now_filter(page):
    """Features 3 and 4: an always-open shop disappears from "Open now" after "Closed today"."""
    from pharmacies.models import Pharmacy
    pharmacy = make_pharmacy(name="E2E Always Open Medicals")
    Pharmacy.objects.filter(pk=pharmacy.pk).update(opens_at=time(0), closes_at=time(0))

    page.goto("/pharmacies/?q=Always+Open&open_now=1")
    expect(page.get_by_text("E2E Always Open Medicals").first).to_be_visible()

    login(page, pharmacy.owner.username)
    page.goto("/dashboard/pharmacy/")
    page.locator("#closedTodayCard").get_by_role("button", name="Closed today").click()
    expect(page.locator("#closedTodayCard")).to_contain_text("Open again today")

    page.goto(f"/pharmacies/{pharmacy.pk}/")
    expect(page.locator(".badge", has_text="Closed today").first).to_be_visible()
    page.goto("/pharmacies/?q=Always+Open")
    page.get_by_label("Open now only").check()
    page.get_by_role("button", name=re.compile("Search|Apply|Find")).first.click()
    page.wait_for_load_state()
    assert "open_now=1" in page.url
    expect(page.locator("body")).not_to_contain_text("E2E Always Open Medicals")


def test_favourite_share_and_report(page):
    """Features 5, 8 and 9."""
    from inventory.models import StockReport
    from requests_app.models import Notification
    pharmacy = make_pharmacy(name="E2E Favourite Medicals")
    inv = make_stock(pharmacy, "Dolo 650", 12)
    customer = make_customer()
    login(page, customer.username)

    page.goto(f"/pharmacies/{pharmacy.pk}/")
    share = page.get_by_role("link", name="Share on WhatsApp")
    assert share.get_attribute("href").startswith("https://wa.me/?text=E2E%20Favourite%20Medicals")
    page.get_by_role("button", name="Save to favourites").click()
    expect(page.get_by_role("button", name=re.compile("Saved to favourites"))).to_be_visible()
    page.goto("/dashboard/customer/")
    expect(page.locator("#favouriteShops")).to_contain_text("E2E Favourite Medicals")

    page.goto(f"/pharmacies/{pharmacy.pk}/")
    page.get_by_role("link", name="Report wrong stock").first.click()
    page.get_by_label("What was wrong?").select_option("NOT_AVAILABLE")
    page.get_by_label("Note (optional)").fill("Shop said none left")
    page.get_by_role("button", name="Send report").click()
    expect(page.locator(".alert").first).to_contain_text("Thank you")
    assert StockReport.objects.filter(inventory=inv, reporter=customer).exists()
    assert Notification.objects.filter(user=pharmacy.owner, message__contains="Dolo 650").exists()
