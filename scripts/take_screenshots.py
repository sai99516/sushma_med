"""
Takes real screenshots of MediFind for the report, saved to docs/screenshots/.

Run from the project folder (needs requirements-dev.txt and `python -m playwright install chromium`):

    python scripts/take_screenshots.py            # screenshots only
    python scripts/take_screenshots.py --video    # also a silent backup demo video (item 36)

It builds a temporary database (migrate + seed_data), adds one partially answered request and an
approval history, starts the app on port 8010 (and a DEBUG=False copy on 8011 for the 404 page),
and saves the screenshots at 1366x768, plus phone screenshots at 390x844 (item 36). With --video it
also records a short phone walkthrough to docs/video/ (WebM, no sound; a backup if the internet
fails during the demo). db.sqlite3 is never touched. Map tiles come from the real
OpenStreetMap server, so it needs internet.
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


def main():
    from playwright.sync_api import sync_playwright

    OUT.mkdir(parents=True, exist_ok=True)
    manage("migrate", "--noinput")
    manage("seed_data")
    pharmacy_id, medicine_id = prepare_data()
    server = start_server(PORT, ENV)
    server_404 = start_server(PORT_404, ENV_404)
    base = f"http://127.0.0.1:{PORT}"
    bapatla = {"latitude": 15.9053, "longitude": 80.4681}
    saved = []

    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch()

            def new_page():
                ctx = browser.new_context(viewport={"width": 1366, "height": 768}, base_url=base,
                                          geolocation=bapatla, permissions=["geolocation"])
                return ctx.new_page()

            def shot(page, name, full_page=False):
                page.wait_for_load_state("networkidle")
                page.wait_for_timeout(800)  # map tiles and charts finish drawing
                page.screenshot(path=str(OUT / f"{name}.png"), full_page=full_page)
                saved.append(name)

            def login(page, username, password):
                page.goto("/accounts/login/")
                page.get_by_placeholder("Enter your username").fill(username)
                page.get_by_placeholder("Enter your password").fill(password)
                page.locator("form button[type=submit]").first.click()
                page.wait_for_load_state()

            # Visitor
            page = new_page()
            page.goto("/")
            shot(page, "01_home")
            page.goto(f"/medicines/search/?q=Dolo&lat={bapatla['latitude']}&lng={bapatla['longitude']}"
                      "&sort=distance")
            page.locator("#btnMapView").click()
            page.locator("#mapContainer").scroll_into_view_if_needed()
            page.evaluate("window.scrollBy(0, -120)")
            shot(page, "02_search_results_map")
            page.goto(f"/medicines/{medicine_id}/?lat={bapatla['latitude']}&lng={bapatla['longitude']}"
                      "&sort=distance")
            shot(page, "03_medicine_detail_distances", full_page=True)

            # Customer
            page = new_page()
            login(page, "customer1", "password123")
            page.goto(f"/requests/create/{pharmacy_id}/{medicine_id}/")
            shot(page, "04_customer_request_form")
            page.goto("/requests/my-requests/")
            shot(page, "05_my_requests_partial")

            # Pharmacy owner
            page = new_page()
            login(page, "clocktower_owner", "password123")
            page.goto("/dashboard/pharmacy/")
            shot(page, "06_pharmacy_dashboard")
            page.goto("/requests/pharmacy-inbox/?status=ALL")
            shot(page, "07_pharmacy_inbox")

            # Admin
            page = new_page()
            login(page, "admin", "admin123")
            page.goto("/dashboard/admin-portal/")
            shot(page, "08_admin_dashboard")
            metro_id = approve_pending_shop()
            page.goto("/pharmacies/manage/list/")
            shot(page, "09_pharmacy_verification")
            page.goto(f"/pharmacies/{metro_id}/")
            page.get_by_text("Approval history").first.scroll_into_view_if_needed()
            page.evaluate("window.scrollBy(0, -150)")
            shot(page, "10_approval_history")

            page.goto("/dashboard/admin-portal/")
            page.get_by_text("Top searched medicines").first.scroll_into_view_if_needed()
            page.evaluate("window.scrollBy(0, -100)")
            shot(page, "12_admin_statistics")

            # Phone screenshots (item 36): 390x844 like a common Android phone
            def phone_page(**extra):
                ctx = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True,
                                          device_scale_factor=2, base_url=base,
                                          geolocation=bapatla, permissions=["geolocation"], **extra)
                return ctx, ctx.new_page()

            _, page = phone_page()
            page.goto("/")
            shot(page, "13_phone_home")
            page.goto(f"/medicines/search/?q=Dolo&lat={bapatla['latitude']}&lng={bapatla['longitude']}"
                      "&sort=distance")
            shot(page, "14_phone_search_results")
            page.goto(f"/medicines/{medicine_id}/?lat={bapatla['latitude']}&lng={bapatla['longitude']}"
                      "&sort=distance")
            shot(page, "15_phone_medicine_detail", full_page=True)
            page.goto(f"/pharmacies/{pharmacy_id}/")
            shot(page, "16_phone_pharmacy_detail")
            login(page, "clocktower_owner", "password123")
            page.goto("/inventory/")
            page.locator("table.table-cards tbody tr").first.scroll_into_view_if_needed()
            page.evaluate("window.scrollBy(0, -80)")
            shot(page, "17_phone_stock_quick_buttons")
            page.goto("/offline/")
            shot(page, "18_phone_offline_page")

            if RECORD_VIDEO:
                record_video(phone_page)

            # 404 page (needs DEBUG=False, so it comes from the second server)
            page = new_page()
            page.goto(f"http://127.0.0.1:{PORT_404}/this-page-does-not-exist/")
            shot(page, "11_page_not_found")
            browser.close()
    finally:
        for proc in (server, server_404):
            proc.terminate()
            proc.wait(timeout=10)

    if RECORD_VIDEO:
        print(f"Saved the demo video to {VIDEO_DIR}")
    print(f"Saved {len(saved)} screenshots to {OUT}:")
    for name in saved:
        print(f"  {name}.png")


if __name__ == "__main__":
    main()
