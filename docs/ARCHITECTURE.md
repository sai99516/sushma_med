# Architecture

How MediFind is built: the parts, the database, who may open what, and the security controls.
Checked against the code of version v3.2 (branch `final/v3.2`, 2026-12-31). Running online at https://medifind-tzh7.onrender.com.

## 1. The big picture

![Architecture diagram](diagrams/architecture.png)

Source: [diagrams/architecture.mmd](diagrams/architecture.mmd). Where it runs online:
[diagrams/deployment.png](diagrams/deployment.png) (source [deployment.mmd](diagrams/deployment.mmd):
phone browser, Render web service in the Singapore region, Neon PostgreSQL over SSL). Data flow: [diagrams/dfd_level0.mmd](diagrams/dfd_level0.mmd)
(context) and `dfd_level1_1` to `dfd_level1_4` in [diagrams/](diagrams/) (main processes and tables). Class
diagram: `class_part1` to `class_part3`; activity diagrams: `activity_customer_1`, `activity_customer_2`, `activity_owner`.

**Diagram pictures.** The `.mmd` files are the source; every diagram also has an up-to-date `.png`.
After changing a `.mmd`, render its PNG again, for example:
`python scripts/render_diagrams.py er_part1` (without a name: all diagrams).

MediFind is one Django project (one program, one database) that renders HTML on the server.

- **Back end:** Python 3.11, Django 5.2.20 (exact versions in `requirements.txt`).
- **Database:** SQLite file `db.sqlite3` locally; PostgreSQL in production when `DATABASE_URL` is set
  (online: Neon, with `sslmode=require`).
- **Front end:** Django templates with Bootstrap 5.3.3, Bootstrap Icons, Leaflet 1.9.4 maps with
  OpenStreetMap tiles, and Chart.js 4.4.1, loaded from CDNs with SRI hashes (a checksum the browser
  verifies). Chart.js is loaded only on the dashboards. No React: every filter reloads the page. The
  only small JavaScript calls are the search suggestions (`/medicines/suggest/`) and `static/js/app.js`
  (text size button, "Use my location", service worker registration).
- **Installable app (PWA):** `/manifest.webmanifest` (name, icons, full screen) and a service worker
  `/sw.js` (`templates/pwa/sw.js`). The service worker keeps the static files and one offline page;
  it never stores HTML pages. The same code runs in the browser and as the installed app. The Android
  APK (v3) is the same site in a Trusted Web Activity made with PWABuilder; `/.well-known/assetlinks.json`
  lets it open without a browser bar ([ANDROID_APK.md](ANDROID_APK.md)).
- **Phone layout:** on screens narrower than 576px, tables with the class `table-cards` turn into
  labelled cards (`static/css/styles.css`), the search filters fold behind a "Search & filters"
  button, and buttons are at least 40px high. An "A+" button makes all text larger and is remembered
  in the browser (`localStorage`).
- **Production server:** Gunicorn runs the app; WhiteNoise serves the CSS/JS files.

## 2. Folder map

| Folder / file | What is in it |
|---|---|
| `config/` | `settings.py` (all settings, read from environment variables; map centre Bapatla, distance choices 1–25 km), `urls.py`, and `views.py` (manifest, service worker, offline and privacy pages) |
| `accounts/` | `User` model with a `role`, registration, login/logout, profile, delete account, notifications page, role decorators, validators |
| `medicines/` | `Medicine` catalogue (with drug schedule) and `SearchLog`, public search, suggestions and detail pages, admin catalogue pages, the `seed_data` command |
| `pharmacies/` | `Pharmacy`, `PharmacyApprovalLog` and `FavouritePharmacy` models, directory and detail pages, profile edit, admin pages, distance helpers |
| `inventory/` | `Inventory` (stock and price of one medicine at one pharmacy) and `StockReport`, the owner's stock pages, quick stock buttons and CSV upload |
| `requests_app/` | `AvailabilityRequest`, `Notification`, `StockAlert` and `PrescriptionImage` models; create, list, inbox, respond, cancel; back-in-stock alerts |
| `dashboard/` | Home page, the three role dashboards, admin statistics and CSV exports (`exports.py`) (no models) |
| `templates/` | HTML templates, one folder per app; `base.html` is the shared layout; `404.html`, `500.html`, `offline.html`, `privacy.html`, `pwa/` (manifest and service worker) |
| `static/` | `css/styles.css` (also the phone card layout), `js/map_popup.js` (safe map popups), `js/app.js`, app icons, one patched Django admin script |
| `tests/`, `e2e/` | Unit tests and browser tests (see [TESTING.md](TESTING.md)) |
| `scripts/` | `setup.py` (one-command setup and `--reset`), `take_screenshots.py` (also `--video`), `render_diagrams.py` (diagram PNGs), `check_doc_links.py` |
| `render.yaml`, `build.sh` | Deployment (see [DEPLOYMENT.md](DEPLOYMENT.md)) |
| `.github/workflows/ci.yml`, `ruff.toml` | CI and lint settings |

Each app uses the same files: `models.py` (tables), `urls.py` (URL → view), `views.py` (reads the
request, checks the role, calls a service, picks a template), `services.py` (business rules and
queries), `forms.py` (input checks) and `admin.py` (Django admin). The admin list pages and the
customer request list query the database directly in the view.

## 3. How one request travels (searching "Dolo")

1. The browser asks for `GET /medicines/search/?q=Dolo&city=Bapatla`.
2. `config/urls.py` → `medicines/urls.py` → `search_medicines_view` (`medicines/views.py`).
   If the city box holds only digits, it is used as a pincode.
3. The service `search_medicine_inventory()` (`medicines/services.py`) starts from stock rows of
   **approved** pharmacies and **active** medicines (never Schedule X), applies the search and filters, adds a stock rank
   (In Stock 0, Low 1, Out 2) and, with the user's location, a distance computed in the database. It
   orders and paginates in the database (10 per page) and builds map pins for that page. The first
   page of a keyword search also writes one `SearchLog` row (words, town, number of in-stock results;
   no user). With no results, "Did you mean …?" offers close spellings (Python's `difflib`).
4. The view renders `templates/medicines/search.html`. Map data goes to JavaScript with `json_script`;
   popups are built with `textContent` in `static/js/map_popup.js`, so text typed by a pharmacy is never
   run as HTML.
5. Context processors add the unread notification count, `show_demo_logins` and the map settings
   (default centre, distance choices) to every page.

A POST works the same way, but the view first validates a form and then redirects with a message.

**Main services:** `register_customer` / `register_pharmacy` (accounts); `search_medicine_inventory`,
`get_medicine_detail_data` (medicines); `calculate_haversine_distance`, `haversine_expression`,
`discover_nearby_pharmacies`, `set_pharmacy_approval`, `apply_pharmacy_profile_update` (pharmacies);
`add_or_update_inventory` (inventory); `create_availability_inquiry`, `respond_to_availability_inquiry`,
`cancel_availability_inquiry`, `cancel_pending_requests_for_medicine` (requests_app); one
`get_*_dashboard_metrics` per role (dashboard).
New in this version: `get_other_brands`, `suggest_medicine_names`, `did_you_mean` (medicines);
`quick_update_stock`, `import_stock_csv` (inventory); `add_stock_alert`, `remove_stock_alert`,
`send_back_in_stock_alerts` (requests_app); `get_not_found_searches`, `get_admin_statistics`
(dashboard). Dashboard and inbox counts use one `aggregate()` query
with `Count(..., filter=Q(...))`.

## 4. Distance and maps

- **Haversine formula:** the straight-line ("great circle") distance between two latitude/longitude
  points on a sphere of radius 6371 km. It is not road distance. The radius choices are 1, 2, 5, 10
  and 25 km (small towns); maps open on Bapatla (`MAP_DEFAULT_CENTER` in `config/settings.py`).
- `calculate_haversine_distance()` (`pharmacies/services.py`) is the Python version.
  `haversine_expression()` (same file) builds the same formula as a database
  expression, so the radius filter, sorting and pagination run in the database, after a cheap
  latitude/longitude box (`bounding_box()`).
- The user's location comes from the browser (HTML5 Geolocation) only after the user allows it. It is
  sent as `lat`/`lng` in the URL. A search does not store it; a home-delivery request does
  (`delivery_lat`, `delivery_lng`).
- OpenStreetMap's tile policy needs a Referer, so `SECURE_REFERRER_POLICY` is
  `strict-origin-when-cross-origin`, every `L.tileLayer` sets the same `referrerPolicy`, and every map
  shows "© OpenStreetMap contributors".
- **Directions** and **WhatsApp** are only links: "Directions" opens Google Maps with the shop's
  coordinates (only for shops that have coordinates), and the map link of a home-delivery request opens it with the
  customer's delivery location, so Google gets that location; WhatsApp opens `wa.me` (on the medicine page
  with a short pre-filled message)
  (`Pharmacy.whatsapp_number` adds 91 to a 10-digit mobile number; landlines get no WhatsApp button).

## 5. Database

![ER diagram, overview](diagrams/er_overview.png)

Source: [diagrams/er_overview.mmd](diagrams/er_overview.mmd); all columns are in
[er_part1.png](diagrams/er_part1.png), [er_part2.png](diagrams/er_part2.png) and [er_part3.png](diagrams/er_part3.png). Twelve models, 27 migrations, 15 named indexes. Django's ORM writes the SQL; there is no raw SQL. Times are stored in UTC and shown in
Asia/Kolkata time.

| Model | Key fields and rules |
|---|---|
| **User** (`accounts`) | Django's user plus `email` (unique), `role` (`CUSTOMER` / `PHARMACY` / `ADMIN`), `phone_number` |
| **Pharmacy** | `owner` one-to-one to User; `registration_number` unique; `city`, `pincode` (6 digits, not starting with 0); optional `latitude`/`longitude`; optional `opens_at`/`closes_at` (equal = open 24 hours, closes before it opens = open overnight); `closed_on` (the "Closed today" date; only today's date counts); `delivers` + `delivery_radius_km` (1–50, measured in a straight line from the shop's coordinates); `approval_status` (`PENDING` / `APPROVED` / `REVOKED`); `is_approved` kept in sync by `save()`. Properties `is_open_now` (Asia/Kolkata time, False when closed today), `offers_delivery`, `delivers_to(lat, lng)` and `whatsapp_number`. `open_now_q()` is the same "open now" rule as a database filter |
| **FavouritePharmacy** | customer + pharmacy (unique together), `created_at`. The customer's saved shops |
| **PharmacyApprovalLog** | one row per approval change: pharmacy, from/to status, `changed_by` (SET_NULL), optional `reason` (max 500), time |
| **Medicine** | name, generic name, strength, dosage form, category, `schedule` (`OTC` / `H` / `H1` / `X`, default OTC), `is_active` (False = archived). Name + strength (ignoring case) + form are unique. Property `needs_prescription` (H or H1) |
| **SearchLog** | one row per keyword search (first page only): `query`, `city`, `in_stock_results`, `created_at`, `is_demo` (example search from `seed_data`). **No user is stored.** Feeds the owner's "searched but not found" card and the admin statistics |
| **Inventory** | pharmacy + medicine (unique together), `quantity`, optional `price` (MRP in rupees, not negative), `availability_status` computed in `save()` (>10 In Stock, 1–10 Low, 0 Out), `updated_at` (drives freshness); optional `min_quantity` (owner's minimum) and `expiry_date` (one date per row; expired = hidden from the public by `Inventory.objects.not_expired()` / `not_expired_q()`). `save()` also starts the back-in-stock alerts (below) |
| **StockReport** | a customer's "wrong stock" report: inventory row, reporter, `reason`, `note` (max 300), `is_resolved`, `resolved_by`, times |
| **AvailabilityRequest** | customer, pharmacy and medicine (pharmacy and medicine are PROTECT, so history is kept); `quantity_requested` (1–1000); `status` (`PENDING` / `CONFIRMED` / `PARTIAL` / `UNAVAILABLE` / `CANCELLED` / `OUT_FOR_DELIVERY` / `DELIVERED`); `is_delivery`, `delivery_address`, `delivery_phone`, `delivery_lat`/`delivery_lng` (home delivery); `available_quantity` (only for PARTIAL, 1 to requested − 1); `cancel_reason` (`CUSTOMER` / `STOCK_REMOVED` / `PHARMACY_REVOKED`); messages up to 1000 characters |
| **Notification** | user, message, `is_read`, optional `request` link (so the owner's "new request" notification is marked read when the request is opened or answered) |
| **StockAlert** | customer + medicine (unique together), `created_at`. "Tell me when this medicine is back in stock" at any approved pharmacy. Sent once, then deleted |
| **PrescriptionImage** | one-to-one with a request: `image` (binary JPEG, at most 1600 px, no EXIF), `size_bytes`, width, height. In its own table so request lists never load the bytes. Stored in the database because Render's free plan has no lasting disk; hidden 30 days after the request is closed and deleted soon after that |

**Back-in-stock trigger.** `Inventory.save()` reads the old quantity first. If the row was new or had
0 units and now has more than 0, it calls `requests_app.services.send_back_in_stock_alerts()`. That
function (only for an approved pharmacy, an active medicine, a row that is not expired, never Schedule X) creates one in-app
notification per alert ("… is back in stock at …, (pharmacy-reported)") and deletes those alerts, in one
transaction. It works the same for the stock form, the quick buttons and the CSV upload.

**Drug schedule rule.** For Schedule H/H1 medicines MediFind shows only the availability and a
"Prescription needed" badge, not advertising; Schedule X medicines cannot be listed (the catalogue form
and Django admin refuse them, and public pages, requests and alerts exclude them).

**Indexes:** besides single indexed columns, 15 named indexes cover the common filters, for example
(pharmacy, availability_status), (customer, status), (pharmacy, -created_at) and (user, is_read).

**Safe changes under load:**
- Registration and approve/revoke run in one transaction; approve/revoke locks the pharmacy row and
  writes the history row in the same transaction.
- Answering or cancelling a request is a conditional `UPDATE … WHERE status='PENDING'`, so only the
  first change wins. Creating a request locks the customer row, so two quick submits cannot both pass
  the duplicate and rate-limit checks.

**Migrations (27):** `accounts` 0001–0003, `inventory` 0001–0005, `medicines` 0001–0005, `pharmacies`
0001–0008, `requests_app` 0001–0006. The four `*_improvements` ones add `Inventory.price`,
`Medicine.schedule` and `SearchLog`, `Pharmacy.opens_at`/`closes_at`, and `StockAlert`. The three
`*_v3_features` ones add delivery, "Closed today" and `FavouritePharmacy` (pharmacies), minimum,
expiry and `StockReport` (inventory), and the delivery fields and `PrescriptionImage` (requests_app).
`medicines` 0005 (v3.2) adds `SearchLog.is_demo`.
New columns have a database default (`db_default`), so the old code keeps working while a deploy
switches over. Apply with `python manage.py migrate`; check with
`python manage.py makemigrations --check`.

## 6. Roles and permissions

`User.role` is `CUSTOMER` (default), `PHARMACY` or `ADMIN`. An **admin** is role ADMIN or a superuser;
`is_staff` alone only opens Django admin (`/admin/`).

| Decorator (`accounts/decorators.py`) | Allows | Not logged in | Wrong role |
|---|---|---|---|
| `@customer_required` | customers and admins | redirect to login with `?next=` | redirect to own dashboard with a message |
| `@pharmacy_required` | pharmacy owners and admins | same | same |
| `@admin_required` | admins | same | same |
| `@require_POST` | POST only | – | GET → 405 |

Every query for private data also includes the owner (for example
`get_object_or_404(Inventory, pk=pk, pharmacy=<own pharmacy>)`), so another user's row gives **404**.

| Area | URLs | Who |
|---|---|---|
| Public | `/`, `/medicines/search/`, `/medicines/suggest/`, `/medicines/<id>/`, `/pharmacies/`, `/pharmacies/<id>/`, `/privacy/`, `/offline/`, `/manifest.webmanifest`, `/sw.js`, `/.well-known/assetlinks.json` | everyone; a non-approved pharmacy only for its owner and admins; the licence number is shown on the shop page, the approval history only to owner and admins; a Schedule X medicine gives 404 |
| Accounts | register, login (visitors); logout (POST); profile, notifications, password change; password reset (only where email is set up, else a message); `/accounts/delete/` (customers only, POST with the password) | logged-in users, except register/login/reset |
| Customer | `/requests/create/<pharmacy>/<medicine>/` (customers only), `/requests/my-requests/`, `/requests/<id>/cancel/` (POST, PENDING only), `/requests/alerts/<medicine>/add/` and `/remove/` (POST, customers only), `/pharmacies/<id>/favourite/` (POST), `/inventory/<id>/report/` (customers only) | customers (admins can view the list) |
| Request details | `/requests/<id>/` and `/requests/<id>/prescription/` (the photo) | **only** the request's customer and the owner of its pharmacy (anyone else, admins too, gets 404) |
| Pharmacy | `/inventory/` (+ add, edit, delete, `<id>/quick/` (POST: +1, −1, out of stock), `upload/`, `upload/sample.csv`), `/requests/pharmacy-inbox/`, `/requests/<id>/respond/`, `/requests/<id>/delivery/` (POST: out for delivery, delivered), `/pharmacies/profile/edit/`, `/pharmacies/profile/closed-today/` (POST) | pharmacy owners; a revoked pharmacy cannot change stock or answer |
| Admin | `/dashboard/admin-portal/` (with statistics), `/dashboard/admin-portal/export/<pharmacies/users/requests>.csv`, `/pharmacies/manage/list/`, `/pharmacies/manage/<id>/toggle-approval/` (POST; approve needs the three checklist ticks: licence, address, phone), `/pharmacies/manage/users/`, `/pharmacies/manage/requests/`, `/medicines/manage/` (+ add, edit), `/inventory/reports/` (+ `<id>/resolve/`, POST) | admins |
| Django admin | `/admin/` | `is_staff` users; everybody else goes to the normal login page (`config/urls.py`) |

There are 62 app URLs (without Django admin's own); anything else shows the 404 page.

## 7. Security

No external penetration test has been done. The controls in the code:

- **Safe settings:** `DEBUG` is False unless set. Without DEBUG, the app refuses to start without a
  `SECRET_KEY`, and `ALLOWED_HOSTS` has no `*` default. With DEBUG off: HTTPS redirect, HSTS, secure
  cookies and `X-Frame-Options: DENY`. Always on: no-sniff, HTTP-only session cookie, the referrer policy
  above.
- **Passwords:** Django's PBKDF2 hashing and its four password validators (minimum 8 characters).
- **Login rate limit** (`login_view()` and `_login_is_blocked()`, `accounts/views.py`): 5 failed logins per
  username + address give HTTP 429 for 15 minutes. Behind Render's proxy the address is the last one in
  `X-Forwarded-For` (`TRUSTED_PROXY_COUNT=1`); it may be shared by many visitors, so the second limit (20 per
  address with any username) is off there and on only without a proxy. The counter lives in local memory, so
  it is per server process.
- **Django admin login:** `/admin/login/` never checks a password itself; it sends everybody who is not staff
  to the normal login page, which has the limit, and then back to `/admin/`.
- **Password reset:** Django's token emails, only where email is set up (`email_is_set_up()`,
  `accounts/views.py`). Without it the page says so and a POST sends nothing.
- **CSRF and POST-only actions:** logout, mark read, cancel request, approve/revoke, stock delete, quick
  stock buttons, stock alerts and delete account only change data on POST, with a CSRF token. The quick
  buttons keep the list filters but only follow a `next` address on this site. `?next=` after login is followed only to this site.
- **Input limits:** quantity 1–1000, messages up to 1000 characters, 6-digit pincode, phone 7–15 digits,
  coordinate ranges, at most 10 requests per customer per hour, no duplicate pending request.
- **SQL injection:** ORM only. **XSS:** templates auto-escape (no `|safe`), data for JavaScript goes
  through `json_script`, map popups use `textContent`.
- **CSV upload (stock):** at most 1 MB and 1000 rows, fixed header, every row checked first; if any row
  is wrong, nothing is imported (all-or-nothing, one transaction) and the wrong rows are listed.
- **CSV export (admin):** a cell that starts with `=`, `+`, `-`, `@`, tab or carriage return gets a `'`
  in front, so a spreadsheet does not run it as a formula (`safe_cell()`, `dashboard/exports.py`).
  The users export has no password column.
- **Service worker:** never caches HTML pages (they can hold private data and stock that must not go
  stale); it caches only same-site `/static/` files and the offline page. POST and other sites are not
  touched.
- **Prescription photos:** JPG/PNG only, at most 8 MB, checked by Pillow (a real image). The pixel size is
  read from the file header first, so an "image bomb" is refused before decoding: at most 52 megapixels for
  a normal phone JPEG, 16 for PNG and unusual JPEG types. Large JPEGs are loaded in reduced size, because the
  free server has only 512 MB of memory. The photo is turned upright and saved again as a
  JPEG of at most 1600 px; saving again drops EXIF (camera, date, GPS). Served only to the request's
  customer and pharmacy owner, with `Cache-Control: private, no-store` and `nosniff`; not in Django admin.
  30 days after the request is closed the photo gives 404 for everybody (`visible_prescriptions()`). It is
  deleted by `purge_old_prescriptions()`, which runs when a request is sent and, at most once in 6 hours per
  server process, when the home page or a dashboard is opened. Demo shops (`Pharmacy.is_demo`) warn the
  customer not to send real data, because their passwords are public.
- **Delivery details:** address, phone and location are shown only to the customer and that pharmacy's
  owner (hidden in Django admin and the admin request monitor). The radius check runs on the server.
- **Android app:** `/.well-known/assetlinks.json` lists only the package from `ANDROID_PACKAGE_NAME` and
  fingerprints from `ANDROID_SHA256_FINGERPRINTS` that have the right format ([ANDROID_APK.md](ANDROID_APK.md)).
- **Delete account:** only for customers, only on POST and only after typing the current password again;
  a GET deletes nothing. Requests, alerts and notifications are deleted with the user.
- **Privacy:** `SearchLog` stores no user; the privacy page (`/privacy/`) says what is stored.
- **Data exposure:** demo logins only with DEBUG on; `seed_data` refuses to run with DEBUG off unless
  `DEMO_SEED=True` with a strong `DEMO_ADMIN_PASSWORD` (online demo); generic error messages and custom
  404/500 pages.
- **Licence number:** shown on the pharmacy's own page, so customers can trust it. This reverses review
  finding N26 by the student's decision. It is still not searchable and not shown in search results or
  the directory, and it is unique, so one licence cannot be used for a second pharmacy. The approval
  history is still only for owner and admins.
- **Known gaps:** a large upload is received before its size is checked (no upload limit in front of
  Django on the free plan; gunicorn's timeout still applies), per-process rate limit, no Content-Security-Policy header, no two-factor login, and
  stock is pharmacy-reported (self-reported).

## 8. Where do I find …?

| I want … | Look in |
|---|---|
| Stock status rule and back-in-stock trigger | `Inventory.save()`, `inventory/models.py` |
| Freshness rule (24h / 48h) | `Inventory.freshness_tier`, `is_stale` and `freshness_label`, `inventory/models.py` |
| Search order | `STOCK_RANK`, `medicines/services.py` |
| Approve / revoke and history | `set_pharmacy_approval()`, `pharmacies/services.py`; `PharmacyApprovalLog`, `pharmacies/models.py` |
| Licence checklist | `APPROVAL_CHECKS`, `pharmacies/views.py` |
| Quick stock buttons, CSV upload | `quick_update_stock()`, `import_stock_csv()`, `inventory/services.py` |
| Back-in-stock alerts | `send_back_in_stock_alerts()`, `requests_app/services.py` |
| Other brands, suggestions, "did you mean" | `get_other_brands()`, `suggest_medicine_names()`, `did_you_mean()` in `medicines/services.py` |
| Admin statistics, CSV exports | `get_admin_statistics()`, `dashboard/services.py`; `dashboard/exports.py` |
| Install, offline, privacy | `config/views.py`, `templates/pwa/`, `templates/offline.html`, `templates/privacy.html` |
| Re-approval after a profile edit | `apply_pharmacy_profile_update()`, `pharmacies/services.py` |
| Request rules | `create_availability_inquiry()`, `requests_app/services.py` |
| "Answered once" and partial answers | `respond_to_availability_inquiry()`, `requests_app/services.py` |
| Cancel when stock is deleted | `inventory_delete_view()`, `inventory/views.py` |
| Settings and their defaults | `config/settings.py` and [DEPLOYMENT.md](DEPLOYMENT.md) |
| Demo data | `medicines/management/commands/seed_data.py` (creates and refreshes); list of demo shops and v3 fields: `medicines/demo_extras.py` |
| Login limit, password reset | `login_view()`, `PasswordResetView`, `accounts/views.py` |
| v3: delivery request and steps | `create_availability_inquiry()`, `update_delivery_status()` in `requests_app/services.py`; `DeliveryRequestForm` in `requests_app/forms.py` |
| v3: "Open now" filter, "Closed today", favourites | `open_now_q()`, `pharmacies/models.py`; `set_closed_today()`, `toggle_favourite()` in `pharmacies/services.py` |
| v3: expiry, minimum, wrong-stock reports | `not_expired_q()`, `inventory/models.py`; `get_stock_alerts()`, `report_wrong_stock()` in `inventory/services.py` |
| v3: prescription photos | `requests_app/images.py`; `prescription_image_view()`, `requests_app/views.py` |
| v3: Android app | `assetlinks_view()`, `config/views.py`; [ANDROID_APK.md](ANDROID_APK.md) |
