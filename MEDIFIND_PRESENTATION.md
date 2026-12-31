# MediFind – Presentation Pack

Matches the code of version v3.2 (branch `final/v3.2`, 2026-12-31). **Live demo: https://medifind-tzh7.onrender.com**
(Render free web service + Neon free PostgreSQL). The demo script below is also an automated browser
test (`e2e/test_00_demo_script.py`), and its pages and logins were checked on the live site.
Test counts: 376 unit tests (27 files) and 79 browser tests (9 files).
Latest results: see [docs/TESTING.md](docs/TESTING.md#4-latest-results). Run the tests yourself before quoting numbers (see section 6, Q11).
Diagrams for the slides: [docs/diagrams/](docs/diagrams/); screenshots: [docs/screenshots/](docs/screenshots/);
backup video: [docs/video/medifind_phone_demo.webm](docs/video/medifind_phone_demo.webm) (screenshots and
video were made on 2026-12-04, before v3).

---

## 1. Quick start (local)

```bash
python scripts/setup.py                  # Windows: py scripts\setup.py
.venv/bin/python manage.py runserver     # Windows: .venv\Scripts\python.exe manage.py runserver
```

Then open http://127.0.0.1:8000. Manual steps (Linux/Mac and Windows) are in the [README](README.md).
The online demo runs at https://medifind-tzh7.onrender.com (Render web service and Neon database,
both in Singapore) with the same demo data; how it was set up is in [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

For a clean demo, start from a fresh database with `python scripts/setup.py --reset` (it keeps a backup
of the old one); otherwise "[DEMO] Patel Nagar Pharmacy" may already be approved from an earlier run.

**Demo logins** (from `medicines/management/commands/seed_data.py`; listed on the login page only when
DEBUG=True, so not on the live site). 26 users: 1 admin, 3 customers, 22 owners.

| Role | Username | Local | Online |
|---|---|---|---|
| Admin (superuser) | `admin` | `admin123` | private `DEMO_ADMIN_PASSWORD` (set in the Render dashboard; not in the repository, not on slides) |
| Customers | `customer1`, `customer2`, `customer3` | `password123` | `password123` |
| Pharmacy owners (approved, 20) | one per shop, named after it: e.g. `clocktower_owner` (big, Bapatla), `repalletown_owner` (big, Repalle), `harbourroad_owner` (village, Nizampatnam); full list in [docs/USER_GUIDE.md](docs/USER_GUIDE.md#7-demo-data) | `password123` | `password123` |
| Pharmacy owners (**pending**) | `patelnagar_owner` ("[DEMO] Patel Nagar Pharmacy", Bapatla), `mayabazar_owner` ("[DEMO] Maya Bazar Pharmacy", Repalle) | `password123` | `password123` |

Seed data: 22 made-up pharmacies marked [DEMO] in 10 towns of Bapatla district (Bapatla, Chirala,
Vetapalem, Karlapalem, Ponnur, Repalle, Nizampatnam, Suryalanka, Pittalavanipalem, Parchur; 20
approved, 2 pending), 81 medicines, 613 stock rows with prices (some backdated to show the freshness badges), 10
requests in five states and 30 example searches. Story data: Lantus Solostar is out of stock everywhere
(for the back-in-stock alert); Dolo 650 is out at some shops while Calpol 650 and Pacimol 650, the same
medicine, are in stock (for "other brands"); Levoflox 500 is only in Repalle and Vertin 16 only in
Ponnur (distance matters).

## 2. Features by role

**Anyone (not logged in)**
- Home page with counts of approved pharmacies, medicines and in-stock listings. Digits typed in the
  "City or Pincode" box search by pincode.
- Medicine search: name, category, dosage form, strength, city, pincode, stock status. Name suggestions
  while typing, and "Did you mean …?" when nothing is found. With the browser's location ("Use my
  location"): radius (1, 2, 5, 10 or 25 km) and sort by nearest. Results are ordered In Stock, Low
  Stock, Out of Stock. List and map view; maps open on Bapatla.
- Each result shows the price (MRP), opening hours with "Open now", and Call, WhatsApp and Directions
  (Google Maps) buttons.
- Medicine detail page ("Use my location" adds distances, nearest first), "Same medicine, other
  brands", and a "Prescription needed" badge for Schedule H/H1 medicines. Pharmacy directory
  (`/pharmacies/`) and pharmacy page with the licence number. Each has a Leaflet map.
- Every result shows "Reported: <date> (X ago)"; reports older than 24h get a "confirm" badge. Stock is
  always "pharmacy-reported". A note says MediFind does not sell medicines.
- Works on phones (cards instead of wide tables, folding filters), can be installed as an app, shows an
  offline page without internet, "A+" button for larger text, privacy page.
- **v3:** "Open now only" filter on medicine search and on `/pharmacies/`; "Home delivery up to N km"
  badge on shop pages and results; "Closed today" badge; **Share on WhatsApp** on shop and medicine
  pages. Expired stock is never shown as available.
- The Android app (APK, release v3.1) is the site packed with PWABuilder ([docs/ANDROID_APK.md](docs/ANDROID_APK.md)).

**Customer**
- Register, log in, Sign Out (button), edit profile, change password, delete my account (needs
  the password). Password reset by email works only where email is set up; the online demo says that it is
  not available.
- Availability request (customers only; quantity 1–1000 + note) to an approved pharmacy that lists the
  medicine. No duplicate pending request for the same medicine and pharmacy; at most 10 requests per hour.
- "Notify me when back in stock" on a medicine no shop has; one in-app notification when a shop has it
  again.
- "My Requests" with status tabs (including Partially Available, e.g. "60 of 100 available"); cancel while
  pending. Cancelled requests say why (by the customer, medicine removed, pharmacy no longer approved).
  Notifications page and dashboard.
- **v3:** **Home delivery**: tick "Home delivery" on a request to a shop that delivers, add address,
  phone and location (must be inside the shop's radius). Cash on delivery; the pharmacy delivers
  itself. Statuses Out for delivery → Delivered. Prescription medicines: "show the prescription at
  delivery".
- **v3:** **Prescription photo** (JPG/PNG, up to 8 MB) with a request. It is compressed and stored in
  the database (not on disk); only the customer and that shop's owner can open it (not even the admin).
  30 days after the request is closed nobody can open it any more and it is deleted. Demo shops show the
  warning "do not send a real prescription, address or phone number".
- **v3:** **Favourite shops** (save on the shop page, listed on the dashboard) and **Report wrong
  stock** on a stock row (the owner gets a notification without the customer's name).

**Pharmacy owner**
- Register the pharmacy (licence number, 6-digit pincode, opening hours, optional map coordinates). It
  starts as **Pending** and is hidden until an admin approves it. One pharmacy per owner.
- Inventory: add from the catalogue with quantity and price ("Set quantity" replaces the number), edit,
  delete (cancels that medicine's pending requests); search, filter, sort. One-tap buttons **+1**,
  **−1**, **Out of stock**. Upload a CSV file of stock (all-or-nothing; sample file to download).
  Status is automatic: more than 10 = In Stock, 1–10 = Low Stock, 0 = Out of Stock.
- Freshness tiers: within 24h, 24–48h, over 48h ("confirm before visiting").
- Request inbox: answer once with Confirm, Partially Available (how many units) or Unavailable, plus a
  message; the customer is notified. Opening a request marks its "new request" notification read.
- Dashboard with a stock chart and "Searched but not found nearby" (what people looked for in the
  town and did not find). Changing name, address or location sends the pharmacy back to Pending;
  changing only the hours does not.
- **v3:** Delivery settings in the profile (delivers yes/no, radius 1–50 km); **Closed today** switch on
  the dashboard (hidden from "Open now" until midnight); delivery steps on the request page.
- **v3:** Per stock row an optional **minimum** and **expiry date**. The dashboard lists items below the
  minimum, expired and "expiring in 30 days"; expired rows are hidden from customers.

**Admin**
- Admin dashboard: counts, pending approvals with a "Review & approve" link, recent requests,
  medicines-per-category chart, statistics (top searches, requests unanswered after 24h, busy towns),
  CSV downloads of pharmacies, users and requests (no passwords; formula-safe).
- Approve (after ticking three checks: licence, address, phone) or revoke pharmacies (Pending /
  Approved / Revoked), with an optional reason. Revoking cancels the pharmacy's pending requests and
  notifies everyone affected. Every change is kept in an approval history shown to the owner and admins.
- Medicine catalogue: add, edit, archive (no delete), with the drug schedule (OTC, H, H1; Schedule X is
  refused). Users list and all-requests monitor (with a Partially Available filter). Django admin at
  `/admin/` (it uses the normal login page, with the same login limit).
- **v3:** **Stock Reports** page: wrong-stock reports from customers, marked resolved by the admin.

## 3. Demo script (about 5 minutes)

Works the same locally (`http://127.0.0.1:8000`) and on the live site
(`https://medifind-tzh7.onrender.com`); the URLs below are paths on either. Online, log in as `admin`
with the private `DEMO_ADMIN_PASSWORD`. **Online, an approval of Patel Nagar stays until the next
deploy**, which sets it back to Pending: after a rehearsal, start a **Manual Deploy** in Render, or do the
same steps with `mayabazar_owner` ("[DEMO] Maya Bazar Pharmacy", Repalle).

| Time | Who | Do this | URL |
|---|---|---|---|
| 0:00 | Visitor | Show the home page and the disclaimer banner at the top ("does not sell medicines", pharmacy-reported stock) | `/` |
| 0:30 | Visitor | Search "Dolo" (Bapatla area); show the results (In Stock first), price, the "Reported … ago" text and the map. Patel Nagar is not there yet | `/medicines/search/?q=Dolo` |
| 1:00 | Admin | Log in as `admin`; show the dashboard and the pending "[DEMO] Patel Nagar Pharmacy" | `/accounts/login/` → `/dashboard/admin-portal/` |
| 1:30 | Admin | Click **Review & approve**, tick the three checks (licence, address, phone), click **Approve** | `/pharmacies/manage/list/?status=pending` |
| 2:00 | Pharmacy | Sign Out (user menu), log in as `patelnagar_owner`; show the approval notification | `/accounts/notifications/` |
| 2:20 | Pharmacy | Add Dolo 650 with 25 units; it shows as "In Stock" | `/inventory/add/` → `/inventory/` |
| 3:00 | Customer | Log in as `customer1` and search "Dolo"; Patel Nagar now appears | `/medicines/search/?q=Dolo` |
| 3:20 | Customer | Click "Request Availability" and send 2 units with the note "Please keep 2 strips for this evening." | `/requests/create/<pharmacy_id>/<medicine_id>/` |
| 3:50 | Pharmacy | Log in as `patelnagar_owner`, open the inbox, **Respond** → confirm with "2 strips kept at the counter until 8 PM." | `/requests/pharmacy-inbox/` → `/requests/<id>/respond/` |
| 4:30 | Customer | Log in as `customer1`; the request shows "Confirmed Available" with the message, plus the notification | `/requests/my-requests/` |
| 5:00 | – | End on the disclaimer: the stock is reported by the pharmacy, not a guaranteed reservation | – |

**Optional: new features (about 1 minute)**
1. Phone view: open the site on a phone (or the browser's phone view at 375px). Show the cards, the
   folding "Search & filters" button and the **A+** button.
2. Other brands: open Dolo 650; under "Same medicine, other brands" show Calpol 650.
3. Back-in-stock alert: as `customer1`, open Lantus Solostar (out of stock everywhere) and click
   **Notify me when back in stock**.
4. Quick buttons: log in as `clocktower_owner`, open the stock list, search "Lantus", tap **+1**.
5. Back as `customer1`: the notification "Lantus Solostar is back in stock at [DEMO] Clock Tower
   Medicals, Bapatla (pharmacy-reported)." is there.

**Optional: v3 features (about 2 minutes)**
1. Open now: search "Dolo", tick **Open now only**; the same on `/pharmacies/`.
2. Delivery: open "[DEMO] Clock Tower Medicals" (badge "Home delivery up to 5 km"). As `customer1`,
   request Telma 40 there, tick **Home delivery**, "Use my location" (or allow a Bapatla location),
   address, phone and a photo (made-up address and phone and a test picture, never a real prescription). As `clocktower_owner`, open the request: address and photo
   are shown; confirm, then **Mark out for delivery** and **Mark delivered**. The customer sees each step.
3. Closed today: as `clocktower_owner`, click **Closed today** on the dashboard; the shop gets the
   badge and drops out of "Open now". Click **Open again today** to undo.
4. Stock alerts: the same dashboard lists items below the minimum, one expired and two expiring soon.
5. As `customer1`: **Save to favourites**, **Share on WhatsApp**, and **Report wrong stock** on a row;
   as `admin`, open **Stock Reports** and resolve it.

Tips:
- Use two browsers (or one private window) to avoid logging out and in.
- Optional extra: as `admin`, open Patel Nagar's pharmacy page and show the approval history (with the
  checklist ticks in the reason).
- Optional extra (partial answer): send a request for 100 units; as the owner choose **Partially Available**
  and enter 60. The customer sees "60 of 100 available".
- Optional extra: as `patelnagar_owner`, change the pharmacy address in the profile. It goes back to
  Pending and disappears from search until the admin approves it again.

## 4. Presentation outline (8 slides)

1. **Problem**
   - In small towns like Bapatla, patients go from shop to shop looking for a medicine.
   - There is no simple way to see which nearby pharmacy reports having it.
   - Phoning each shop takes time, especially when the need is urgent.
2. **Solution**
   - One search for a medicine across approved local pharmacies, with price, hours and directions.
   - Pharmacies update their own stock (form, one-tap buttons, CSV); every result shows when it was
     last reported.
   - Customers ask the pharmacy to confirm before they travel, or get an alert when it is back in stock.
3. **Tech stack**
   - Python 3.11, Django 5.2, SQLite (local) / PostgreSQL on Neon (production, SSL).
   - Bootstrap 5, Leaflet maps (OpenStreetMap), Chart.js; server-rendered Django templates; installable
     web app (manifest + service worker).
   - Gunicorn + WhiteNoise, deployed with a Render Blueprint (`render.yaml`, `build.sh`), Singapore
     region, free plan: https://medifind-tzh7.onrender.com.
4. **Architecture**
   - Six Django apps: accounts, pharmacies, medicines, inventory, requests_app, dashboard.
   - URL → view (role check) → `services.py` (business rules) → template.
   - 12 models: User (role), Pharmacy, PharmacyApprovalLog, FavouritePharmacy, Medicine, SearchLog,
     Inventory, StockReport, AvailabilityRequest, PrescriptionImage, Notification, StockAlert
     (27 migrations). Show `docs/diagrams/architecture.png`,
     `er_diagram.png`, `dfd_level0.png`, `dfd_level1.png` and `deployment.png`.
5. **Main features**
   - Search with filters, suggestions and distance (Haversine, computed in the database), with a map.
   - Pharmacy approval with a licence checklist and three states; only approved pharmacies are public.
   - Automatic stock status, freshness wording; request → answer once (confirm / partial / unavailable)
     → notification; back-in-stock alerts.
   - Phone layout, install as an app, offline page, larger text; prescription badge, Schedule X refused.
   - v3: home delivery by the pharmacy (radius check, cash on delivery), prescription photo in the
     database, "Open now" / "Closed today", expiry and minimum stock, wrong-stock reports, favourites,
     WhatsApp share, Android APK via PWABuilder.
6. **Demo** (section 3).
7. **Testing and security**
   - 376 unit/integration tests and 79 browser tests (Playwright); lint and CI on every push.
     A test-case table is in the report (section 6.2).
   - Role checks plus owner-scoped queries (404 for other users' data), POST-only actions, CSRF,
     login rate limit, safe map popups, safe CSV upload and export, safe production defaults.
8. **Limitations and future work** (section 5), and the user test results (`docs/USER_TEST.md`).

## 5. Limitations and future work (honest list)

**Limitations**
- Stock is **pharmacy-reported**; the app cannot check it. A result is not a reservation.
- No automatic sync: stock changes only when the owner edits it (form, buttons or CSV).
- No payment, online ordering or reservation. MediFind does not sell medicines; home delivery is
  arranged and done by the pharmacy itself, cash on delivery. A prescription photo is only shown to the
  shop, which must still check the original paper prescription at delivery.
- Notifications (also back-in-stock alerts) are in-app only. Email is used only for password reset,
  and only where the `EMAIL_*` settings are filled in. Render's free plan blocks SMTP, so online the reset
  page says that it is not available.
- English only. The Android app is the website in a Trusted Web Activity (made with PWABuilder), not a
  native app; it is not in the Play Store yet.
- "Open now" uses the hours the owner entered and the "Closed today" switch; holidays are not known.
- The delivery radius is a straight line from the shop, and the customer's location comes from the
  browser.
- Distance is a straight line (Haversine), not road distance. Pharmacies without coordinates have no
  distance.
- The login rate limit is per server process (in-memory cache).
- No external security test has been done. Not medical advice.

**Future work**
- Telugu language for the main pages.
- Publish the Android app in the Play Store.
- SMS alerts for new requests, answers and restocks.
- Connect to pharmacy billing (POS) software for automatic stock updates (with batch expiry dates) and stock history.
- Reminders and online ordering/payment, only after checking India's legal rules.
- Road distance; a shared cache (for example Redis) for the rate limit.

## 6. Likely questions (short answers)

1. **How do you stop one pharmacy from editing another's stock?**
   Edit, delete and the quick buttons look the row up together with the logged-in owner's pharmacy
   (`inventory_edit_view()` and `inventory_delete_view()` in `inventory/views.py`, `quick_update_stock()` in
   `inventory/services.py`). Anything else is 404.
2. **How do you know the stock is correct?**
   We don't. It is reported by the pharmacy. We show when it was last updated, warn after 24h, and let
   the customer ask the pharmacy to confirm.
3. **How is "In Stock / Low / Out" decided?**
   In `Inventory.save()`: more than 10 is In Stock, 1–10 Low Stock, 0 Out of Stock (`inventory/models.py`).
   The same `save()` sends the back-in-stock alerts when a row goes from 0 to more than 0.
4. **How is the search ordered?**
   By an explicit rank: In Stock, Low Stock, Out of Stock, then newest update (`STOCK_RANK`,
   `medicines/services.py`). With location, "sort by distance" puts the nearest first.
5. **How do you calculate distance?**
   Haversine formula on the browser's location and the pharmacy's latitude/longitude. In Python
   (`calculate_haversine_distance()`) and as a database expression for filtering and sorting
   (`haversine_expression()`), both in `pharmacies/services.py`.
6. **Why must pharmacies be approved, and what if one changes its address?**
   To keep fake pharmacies out. The admin ticks licence, address and phone checks before approving.
   Public queries filter on approval. Changing name, address or location sends an approved pharmacy
   back to Pending (`apply_pharmacy_profile_update()`, `pharmacies/services.py`). A revoked pharmacy is hidden and cannot change stock
   or answer requests. Every change is stored with who, when and a reason (`PharmacyApprovalLog`,
   `pharmacies/models.py`).
7. **How are roles handled?**
   `User.role` plus decorators in `accounts/decorators.py`. Admin = role ADMIN or superuser
   (`User.is_admin_user`, `accounts/models.py`); `is_staff` alone is not enough. Admins may also open customer pages.
8. **Can a pharmacy change its answer, or answer a cancelled request?**
   No. Only a PENDING request can change, through a conditional database update in a transaction
   (`respond_to_availability_inquiry()`, `requests_app/services.py`).
9. **Is it safe against CSRF, SQL injection and XSS?**
   CSRF middleware and tokens on every POST form; ORM only, no raw SQL; templates auto-escape, map data
   goes through `json_script`, and popups use `textContent` (`static/js/map_popup.js`). Tested with a
   stored XSS payload in the browser tests. CSV exports escape cells that look like formulas. No
   external penetration test yet.
10. **What stops someone guessing passwords?**
    After 5 failed logins for one username from one address, more attempts are blocked for up to 15 minutes
    with HTTP 429 (`login_view()`, `accounts/views.py`). `/admin/` uses the same login page, so it has the
    same limit. A second limit (20 per address with any username) works only without a proxy: on Render many
    visitors may share one address, and one person could block everybody.
11. **How did you test it?**
    376 Django tests (`python manage.py test tests`) and 79 Playwright browser tests (`python -m pytest e2e`)
    that fail on any console error. Details and the test-case table in `docs/TESTING.md`.
12. **What database do you use?**
    SQLite locally, PostgreSQL in production (a free Neon database, connected with `sslmode=require`);
    `DATABASE_URL` decides. Neon was chosen because its free plan does not expire.
13. **What would you improve first?**
    Telugu pages, SMS alerts, and automatic stock sync with pharmacy billing software.
14. **Why is there no Telugu version yet?**
    It needs every page and message translated and checked by a native speaker. Django supports
    translations, so it is the first item of future work; this version is English only.
15. **Why a PWA and not a native Android app?**
    One code base: the same Django pages work in the browser and as the installed app, with an icon,
    full screen and an offline page. The APK is made with PWABuilder (Trusted Web Activity); the site
    proves it trusts the app through `/.well-known/assetlinks.json` (`docs/ANDROID_APK.md`). A native
    app would be a second code base to build, test and publish.
16. **What are Schedule H and Schedule X, and why do you treat them differently?**
    They are Indian drug schedules. Schedule H/H1 medicines need a prescription, so MediFind shows only
    the availability and a "Prescription needed" badge, not advertising. Schedule X (strong
    narcotic/psychotropic drugs) cannot be listed at all: the catalogue refuses it, to avoid misuse.
17. **Where is the data hosted?**
    The web service runs on Render and the PostgreSQL database on Neon, both in Singapore (closest to
    India); the app talks to the database over SSL.
    The user's location is never stored, and searches are logged without the user.
18. **Where is the prescription photo stored, and who can see it?**
    In the database (Render's free plan has no permanent disk): re-encoded as a JPEG (max 1600 px, EXIF
    and location removed), max 8 MB upload, JPG/PNG only (`requests_app/images.py`). Only the customer
    and the owner of that shop can open it; anyone else gets 404, also the admin
    (`can_view_prescription`, `requests_app/services.py`). It is never cached. 30 days after the
    request is closed it gives 404 for everybody and is deleted.
19. **How do you check the delivery address is in range?**
    The browser sends the location; the server checks it with Haversine against the shop's radius
    (`Pharmacy.delivers_to`, `pharmacies/models.py`) and refuses the request if it is too far.
20. **What does the user test show?**
    [TODO: fill in after the user test: how many people, how many tasks they finished alone, the main
    problem found and what was changed. Plan and table: `docs/USER_TEST.md`.]

## 7. Checks before presenting

1. Run `python manage.py test tests` (and, if time allows, `python -m pytest e2e`) on the presenting machine.
2. Run `python scripts/setup.py --reset` (Windows: `py scripts\setup.py --reset`), so Patel Nagar is
   pending again and Lantus is out of stock everywhere.
3. Make sure `.env` has `DEBUG=True` (the demo logins and `seed_data` need it).
4. Open two browsers (one normal, one private) before starting.
5. If you use the online demo (https://medifind-tzh7.onrender.com), open it a minute early: the free
   plan sleeps and the first page can take about a minute to load. Check that "[DEMO] Patel Nagar
   Pharmacy" is still pending (it is not in the Nearby Pharmacies list); if not, use Maya Bazar (see
   section 3). A **Manual Deploy** in Render on the morning of the demo (and after a rehearsal) makes
   the demo data fresh: both pending shops, stock (Lantus out of stock again), dates and demo passwords.
6. Keep the backup video [docs/video/medifind_phone_demo.webm](docs/video/medifind_phone_demo.webm)
   (silent, made with `python scripts/take_screenshots.py --video`) and the phone screenshots ready in
   case the internet fails.

## 8. Android app download (release v3.1)

- The Android app is published on GitHub Releases: **https://github.com/sai99516/sushma_med/releases/download/v3.1/MediFind.apk** (release page: https://github.com/sai99516/sushma_med/releases/tag/v3.1).
- QR codes for the slides or a printout: [docs/qr/medifind_apk_download.png](docs/qr/medifind_apk_download.png)
  (APK) and [docs/qr/medifind_live_site.png](docs/qr/medifind_live_site.png) (website).
- Installing: allow "Install unknown apps"; the Play Protect warning is normal (not from the Play Store).
  iPhone: open the website in Safari → Share → Add to Home Screen.
