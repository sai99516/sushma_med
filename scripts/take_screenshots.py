"""
Takes real screenshots of MediFind for the report, saved to docs/screenshots/.

Run from the project folder (needs requirements-dev.txt and `python -m playwright install chromium`):

    python scripts/take_screenshots.py            # screenshots only
    python scripts/take_screenshots.py --only 07 08   # only these pictures (start of the name)
    python scripts/take_screenshots.py --only install # only the pictures of the install window
    python scripts/take_screenshots.py --video    # also a silent backup demo video (item 36)

It builds a temporary database (migrate + seed_data), adds example requests (one partly answered, one
with home delivery and a generated TEST picture as the prescription photo) and an approval history,
starts the app on port 8010 (and a DEBUG=False copy on 8011 for the 404 page and the password reset
message), and saves all pictures. db.sqlite3 is never touched. Only demo data is shown.

The pictures are made for an A4 report (text width 15 cm): laptop pages are cut to the important
card, whole pages are 800 px wide, wide tables 1240 px (for a landscape page), phone pages 390x844, all
with double resolution. Each picture shows the important
part of the page, about one screen high, and ends at the border of a card, not in the middle of it.

The five install_* pictures go to static/images/screenshots/ (JPEG, sizes as in the web app manifest).

With --video it also records a short phone walkthrough to docs/video/ (WebM, no sound; a backup if the
internet fails during the demo). Map tiles come from the real OpenStreetMap server, so it needs internet.
"""
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "screenshots"
PORT, PORT_404 = 8010, 8011
PY = str(ROOT / ".venv/bin/python") if (ROOT / ".venv/bin/python").exists() else sys.executable

TMP = Path(tempfile.mkdtemp(prefix="medifind_shots_"))
ENV = {**os.environ, "DEBUG": "True", "DATABASE_URL": f"sqlite:///{TMP / 'shots.sqlite3'}"}
ENV_404 = {**ENV, "DEBUG": "False", "SECRET_KEY": "screenshots-only-not-secret", "ALLOWED_HOSTS": "127.0.0.1",
           "SECURE_SSL_REDIRECT": "False", "USE_MANIFEST_STATIC": "False"}

# Same optional system-library folder as e2e/conftest.py (Chromium on no-sudo Linux setups).
_extra_libs = Path.home() / ".local/pwlibs/root/usr/lib/x86_64-linux-gnu"
if _extra_libs.is_dir():
    os.environ["LD_LIBRARY_PATH"] = f"{_extra_libs}:{os.environ.get('LD_LIBRARY_PATH', '')}"


RECORD_VIDEO = "--video" in sys.argv
VIDEO_DIR = ROOT / "docs" / "video"
ONLY = tuple(sys.argv[sys.argv.index("--only") + 1:]) if "--only" in sys.argv else ()
INSTALL_DIR = ROOT / "static" / "images" / "screenshots"


def record_video(phone_page):
    """Item 36: a silent walkthrough on a phone screen (search, details, request), saved as WebM."""
    VIDEO_DIR.mkdir(parents=True, exist_ok=True)
    ctx, page = phone_page(record_video_dir=str(VIDEO_DIR), record_video_size={"width": 390, "height": 844})
    pause = 1500
    page.goto("/")
    page.wait_for_timeout(pause)
    page.get_by_placeholder("Search medicine", exact=False).first.fill("Dolo")
    page.wait_for_timeout(pause)
    page.locator("button.btn-search-main").click()
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(pause)
    page.locator("#btnGeoLocationPhone").click()
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(pause)
    page.mouse.wheel(0, 600)
    page.wait_for_timeout(pause)
    page.locator("#resultsList h5 a").first.click()
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(pause)
    for _ in range(4):
        page.mouse.wheel(0, 500)
        page.wait_for_timeout(pause)
    page.goto("/accounts/login/")
    page.get_by_placeholder("Enter your username").fill("customer1")
    page.get_by_placeholder("Enter your password").fill("password123")
    page.wait_for_timeout(pause)
    page.locator("form button[type=submit]").first.click()
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(pause)
    page.goto("/requests/my-requests/")
    page.wait_for_timeout(pause * 2)
    video = page.video
    ctx.close()  # the video file is written when the context closes
    target = VIDEO_DIR / "medifind_phone_demo.webm"
    Path(video.path()).replace(target)


def manage(*args):
    subprocess.run([PY, "manage.py", *args], cwd=ROOT, env=ENV, check=True, stdout=subprocess.DEVNULL)


def start_server(port, env):
    proc = subprocess.Popen([PY, "manage.py", "runserver", f"127.0.0.1:{port}", "--noreload"],
                            cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    end = time.time() + 30
    while time.time() < end:
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) == 0:
                return proc
        time.sleep(0.2)
    proc.terminate()
    raise RuntimeError(f"server did not start on port {port}")


def prepare_data():
    """Adds a partial answer and an approval history to the seeded data (through the app's services)."""
    os.environ.update({"DEBUG": "True", "DATABASE_URL": ENV["DATABASE_URL"],
                       "DJANGO_SETTINGS_MODULE": "config.settings",
                       # Playwright's sync API runs an event loop; the ORM is used from plain code only.
                       "DJANGO_ALLOW_ASYNC_UNSAFE": "true"})
    sys.path.insert(0, str(ROOT))
    import django
    django.setup()
    from accounts.models import User
    from inventory.models import Inventory
    from pharmacies.models import Pharmacy
    from requests_app.services import create_availability_inquiry, respond_to_availability_inquiry

    shop = Pharmacy.objects.get(owner__username="clocktower_owner")
    item = (Inventory.objects.filter(pharmacy=shop, medicine__medicine_name__icontains="Dolo").first()
            or Inventory.objects.filter(pharmacy=shop).first())
    customer = User.objects.get(username="customer1")
    req = create_availability_inquiry(customer, shop, item.medicine, 100, "Needed for my family this week.")
    respond_to_availability_inquiry(req.pk, shop, "PARTIAL", "60 strips ready at the counter; rest on Monday.",
                                    available_quantity=60)
    # One new pending request so the owner's inbox has something to answer.
    other_item = Inventory.objects.filter(pharmacy__owner__username="srilakshmi_owner", quantity__gt=0).first()
    create_availability_inquiry(customer, other_item.pharmacy, other_item.medicine, 2, "Will pick up tonight.")
    return item.pharmacy.pk, item.medicine.pk


def approve_pending_shop():
    from accounts.models import User
    from pharmacies.models import Pharmacy
    from pharmacies.services import set_pharmacy_approval
    admin = User.objects.get(username="admin")
    metro = Pharmacy.objects.get(owner__username="patelnagar_owner")
    set_pharmacy_approval(metro.pk, True, admin)
    set_pharmacy_approval(metro.pk, False, admin, reason="Licence copy expired; please upload the renewed licence.")
    set_pharmacy_approval(metro.pk, True, admin, reason="Renewed licence checked.")
    return metro.pk


def make_test_prescription():
    """A generated picture, clearly not a real prescription."""
    from PIL import Image, ImageDraw, ImageFont
    img = Image.new("RGB", (900, 560), "#fdfdf5")
    draw = ImageDraw.Draw(img)
    draw.rectangle((15, 15, 885, 545), outline="#2f5d8a", width=5)
    lines = (("TEST PICTURE", 80, "#b00020"), ("not a real prescription", 50, "#333333"),
             ("Medicine: Telma 40", 44, "#333333"), ("Doctor: Example    Patient: Example", 38, "#333333"))
    y = 70
    for text, size, colour in lines:
        draw.text((450, y), text, fill=colour, anchor="ma", font=ImageFont.load_default(size))
        y += size + 50
    path = TMP / "test_prescription.png"
    img.save(path)
    return str(path)


class Camera:
    """Saves pictures: the screen, or only the area around some elements."""

    def __init__(self):
        self.saved = []

    @staticmethod
    def settle(page):
        page.wait_for_load_state("networkidle")
        page.evaluate("document.fonts.ready")
        page.wait_for_timeout(900)  # map tiles and charts finish drawing
        # A half-loaded map must not end up in the report.
        page.wait_for_function(
            "[...document.querySelectorAll('img.leaflet-tile')].every(t => t.complete && t.naturalWidth > 0)")

    def screen(self, page, name, at=None, gap=90):
        """One screen; `at` is scrolled to just below the sticky menu."""
        if at is not None:
            at.first.scroll_into_view_if_needed()
            top = at.first.bounding_box()["y"]
            page.evaluate("y => window.scrollBy({top: y, behavior: 'instant'})", top - gap)
        self.settle(page)
        self._save(page, name)

    def area(self, page, name, *parts, until=None, pad=14):
        """The smallest rectangle around all the parts (they may be outside the screen); `until`: stop below it."""
        page.evaluate("window.scrollTo({top: 0, behavior: 'instant'})")
        self.settle(page)
        boxes = [part.first.bounding_box() for part in parts]
        width = page.evaluate("document.documentElement.clientWidth")
        left = max(0, min(b["x"] for b in boxes) - pad)
        top = max(0, min(b["y"] for b in boxes) - pad)
        right = min(width, max(b["x"] + b["width"] for b in boxes) + pad)
        bottom = max(b["y"] + b["height"] for b in boxes) + pad
        if until is not None:
            last = until.bounding_box()
            bottom = last["y"] + last["height"] + min(pad, 8)
        self._save(page, name, full_page=True,
                   clip={"x": left, "y": top, "width": right - left, "height": bottom - top})

    def _save(self, page, name, **options):
        if ONLY and not name.startswith(ONLY):
            return
        if name.startswith("install_"):
            page.screenshot(path=str(INSTALL_DIR / f"{name.removeprefix('install_')}.jpg"), type="jpeg", quality=85)
        else:
            page.screenshot(path=str(OUT / f"{name}.png"), **options)
        self.saved.append(name)


def main():
    from playwright.sync_api import sync_playwright

    OUT.mkdir(parents=True, exist_ok=True)
    manage("migrate", "--noinput")
    manage("seed_data")
    pharmacy_id, medicine_id = prepare_data()
    prescription = make_test_prescription()
    from inventory.models import Inventory
    from medicines.models import Medicine
    from requests_app.models import AvailabilityRequest
    telma_id = Medicine.objects.get(medicine_name__icontains="Telma 40").pk
    lantus_id = Medicine.objects.get(medicine_name__icontains="Lantus").pk
    server = start_server(PORT, ENV)
    server_404 = start_server(PORT_404, ENV_404)
    base, base_404 = f"http://127.0.0.1:{PORT}", f"http://127.0.0.1:{PORT_404}"
    bapatla = {"latitude": 15.9053, "longitude": 80.4681}
    here = f"lat={bapatla['latitude']}&lng={bapatla['longitude']}&sort=distance"
    cam = Camera()

    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch()

            def new_page(width=1000, height=640, scale=2):
                ctx = browser.new_context(viewport={"width": width, "height": height}, device_scale_factor=scale,
                                          base_url=base, geolocation=bapatla, permissions=["geolocation"])
                return ctx.new_page()

            def phone_page(**extra):  # like a common Android phone
                ctx = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True,
                                          device_scale_factor=2, base_url=base,
                                          geolocation=bapatla, permissions=["geolocation"], **extra)
                return ctx, ctx.new_page()

            def login(page, username, password):
                page.goto("/accounts/login/")
                page.get_by_placeholder("Enter your username").fill(username)
                page.get_by_placeholder("Enter your password").fill(password)
                page.locator("form button[type=submit]").first.click()
                page.wait_for_load_state()

            def card(page, text):
                return page.locator(".med-card", has=page.get_by_text(text))

            def results(page):
                return page.locator(".col-lg-9", has=page.locator("#resultsList"))

            def row(page, index):
                return page.locator("tbody tr").nth(index)

            # Visitor
            page = new_page(width=800, height=770)
            page.goto("/")
            cam.screen(page, "01_home")
            page.goto(f"{base_404}/this-page-does-not-exist/")
            cam.area(page, "11_page_not_found", page.locator("body"), until=page.locator("main"), pad=0)
            page = new_page()
            page.goto(f"/medicines/search/?q=Dolo&{here}")
            page.locator("#btnMapView").click()
            page.locator("#mapContainer").wait_for()
            cam.area(page, "02_search_results_map", results(page), until=page.locator("#mapContainer"))
            page.goto(f"/medicines/{medicine_id}/?{here}")
            shops = page.locator(".med-card", has=page.locator("#detailLocationBar"))
            cam.area(page, "03_medicine_detail_distances", shops,
                     until=shops.locator("div.border", has=page.get_by_role("link", name="Directions")).nth(1))
            page.goto("/medicines/search/?q=paracetmol")
            cam.area(page, "19_did_you_mean", results(page), pad=6,
                     until=page.get_by_role("link", name="Reset All Filters"))
            page.goto("/accounts/login/")
            cam.area(page, "20_sign_in", page.locator(".med-card"))
            page.goto("/accounts/register/customer/")
            cam.area(page, "21_register_customer", page.locator(".med-card"))
            page.goto("/accounts/register/pharmacy/")
            store = page.locator("h5", has_text="Pharmacy Store Details")
            cam.area(page, "22_register_pharmacy_account", page.locator(".med-card h3"), page.locator("form"),
                     until=page.get_by_text("Confirm Password").locator("xpath=.."))
            cam.area(page, "22_register_pharmacy_store", store, page.get_by_role("button", name="Submit Pharmacy"))
            page.goto(f"{base_404}/accounts/password-reset/")
            cam.area(page, "23_password_reset_message", page.locator(".med-card"))

            # Customer
            page = new_page()
            login(page, "customer1", "password123")
            page.goto(f"/pharmacies/{pharmacy_id}/")
            page.get_by_role("button", name="Save to favourites").click()
            page.goto("/dashboard/customer/")
            cam.area(page, "25_favourite_shops", page.locator("#favouriteShops"))
            page.goto(f"/medicines/{lantus_id}/")
            cam.area(page, "31_back_in_stock_alert",
                     page.locator(".med-card", has=page.locator("#stockAlertBox")), until=page.locator("#stockAlertBox"))
            page.goto(f"/requests/create/{pharmacy_id}/{medicine_id}/")
            cam.area(page, "04_customer_request_form", page.locator(".med-card"),
                     until=page.locator("#deliveryBox"))
            page.goto(f"/requests/create/{pharmacy_id}/{telma_id}/")
            page.get_by_label("Home delivery", exact=False).check()
            page.locator("#btnDeliveryLocate").click()
            page.get_by_text("Location added.").wait_for()
            page.get_by_label("Delivery address").fill("12 Example Street, near the test park")
            page.get_by_label("Phone for the delivery person").fill("+91 9000000000")
            cam.area(page, "26_home_delivery_request", page.locator("#deliveryBox"))
            photo = page.get_by_label("Prescription photo", exact=False)
            photo.set_input_files(prescription)
            cam.area(page, "27_prescription_photo_warning", photo.locator("xpath=.."))
            page.get_by_role("button", name="Send Request").click()
            page.wait_for_load_state()
            delivery = AvailabilityRequest.objects.filter(is_delivery=True, medicine_id=telma_id).latest("pk")
            page.goto(f"/inventory/{Inventory.objects.get(pharmacy_id=pharmacy_id, medicine_id=medicine_id).pk}/report/")
            page.get_by_label("What was wrong?").select_option("WRONG_PRICE")
            page.get_by_label("Note (optional)").fill("The shop asked for a higher price.")
            cam.area(page, "32_report_wrong_stock", page.locator(".med-card"))
            page.get_by_role("button", name="Send report").click()
            page.wait_for_load_state()

            # Pharmacy owner
            page = new_page(width=800)
            login(page, "clocktower_owner", "password123")
            page.goto("/dashboard/pharmacy/")
            cam.area(page, "06_pharmacy_dashboard", page.locator("body"), until=page.locator("#closedTodayCard"), pad=0)
            cam.area(page, "36_owner_stock_checks", page.locator("#closedTodayCard"), page.locator("#ownerStockAlerts"))
            page = new_page()
            login(page, "clocktower_owner", "password123")
            page.goto(f"/requests/{delivery.pk}/respond/")
            cam.area(page, "28_owner_sees_delivery_and_photo", page.locator(".med-card .bg-light.border"))
            page.get_by_label("Pharmacy message", exact=False).or_(page.locator("form textarea")).first.fill(
                "In stock. We deliver today before 8 PM.")
            page.get_by_role("button", name="Send Response").click()
            page.wait_for_load_state()
            page.goto(f"/requests/{delivery.pk}/")
            cam.area(page, "29_delivery_step_1", page.locator(".med-card"))
            page.get_by_role("button", name="Mark out for delivery").click()
            page.wait_for_load_state()
            cam.area(page, "30_delivery_step_2", page.locator(".med-card"))
            page.goto("/inventory/upload/")
            cam.area(page, "35_csv_upload", page.locator(".med-card"))
            page = new_page(width=1240)
            login(page, "clocktower_owner", "password123")
            page.goto("/requests/pharmacy-inbox/?status=ALL")
            cam.area(page, "07_pharmacy_inbox", page.locator(".med-card"), until=row(page, 3))
            page = new_page(width=1400)
            login(page, "clocktower_owner", "password123")
            page.goto("/inventory/?sort=name")
            cam.area(page, "34_stock_list_low_and_expiry", page.locator("table"),
                     until=row(page, 3))

            # Customer again: the answers
            page = new_page(width=1240)
            login(page, "customer1", "password123")
            page.goto("/requests/my-requests/")
            cam.area(page, "05_my_requests_partial", page.locator(".med-card"), until=row(page, 2))
            page = new_page(width=800)
            login(page, "customer1", "password123")
            page.goto("/dashboard/customer/")
            cam.area(page, "24_customer_dashboard", page.locator("body"),
                     until=page.locator("#otherRequestStates"), pad=0)

            # Admin
            page = new_page(width=1240)
            login(page, "admin", "admin123")
            page.goto("/dashboard/admin-portal/")
            cam.area(page, "08_admin_dashboard", page.locator("body"),
                     until=page.locator(".stat-tile", has_text="Completed"), pad=0)
            cam.area(page, "12_admin_statistics", card(page, "Top searched medicines"), card(page, "Unanswered requests"),
                     card(page, "Busy towns"))
            page.goto("/inventory/reports/")
            cam.area(page, "33_admin_stock_reports", page.locator(".med-card", has=page.locator("table")))
            pending_id = approve_pending_shop()
            page.goto("/pharmacies/manage/list/")
            cam.area(page, "09_pharmacy_verification", page.locator(".med-card", has=page.locator("table")),
                     until=row(page, 1))
            page.goto(f"/pharmacies/{pending_id}/")
            cam.area(page, "10_approval_history", page.get_by_text("Approval history").locator("xpath=.."))

            # Phone
            _, page = phone_page()
            page.goto("/")
            cam.screen(page, "13_phone_home")
            page.goto(f"/medicines/search/?q=Dolo&{here}")
            cam.screen(page, "14_phone_search_results")
            page.goto(f"/medicines/{medicine_id}/?{here}")
            cam.screen(page, "15_phone_medicine_detail", at=page.locator("#detailLocationBar"))
            page.goto(f"/pharmacies/{pharmacy_id}/")
            cam.screen(page, "16_phone_pharmacy_detail")
            login(page, "clocktower_owner", "password123")
            page.goto("/inventory/")
            cam.screen(page, "17_phone_stock_quick_buttons", at=page.locator("table.table-cards tbody tr"), gap=20)
            page.goto("/offline/")
            cam.screen(page, "18_phone_offline_page")

            # Install window of the app (web app manifest): 780x1688 and 1366x768 pixels
            _, page = phone_page()
            page.goto("/")
            cam.screen(page, "install_phone-home")
            page.goto(f"/medicines/search/?q=Dolo&{here}")
            cam.screen(page, "install_phone-search")
            page.goto(f"/pharmacies/{pharmacy_id}/")
            cam.screen(page, "install_phone-pharmacy")
            page = new_page(width=1366, height=768, scale=1)
            page.goto("/")
            cam.screen(page, "install_desktop-home")
            page.goto(f"/medicines/search/?q=Dolo&{here}")
            page.locator("#btnMapView").click()
            cam.screen(page, "install_desktop-search")

            if RECORD_VIDEO:
                record_video(phone_page)
            browser.close()
    finally:
        for proc in (server, server_404):
            proc.terminate()
            proc.wait(timeout=10)

    if RECORD_VIDEO:
        print(f"Saved the demo video to {VIDEO_DIR}")
    print(f"Saved {len(cam.saved)} pictures:")
    for name in sorted(cam.saved):
        print(f"  {name}")


if __name__ == "__main__":
    main()
