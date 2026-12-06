# MediFind – Code Review

Read-only review (2026-11-18). Nothing was run. **IN CODE** means I saw it in the file and line given. **LIKELY** means it is inferred and not proven.

---

## 1. Summary

- MediFind is a Django website that helps people find medicines at nearby pharmacies.
- It has three roles: **Customer**, **Pharmacy owner** and **Admin** (`accounts/models.py:5-9`).
- Pharmacy owners register, wait for an admin to approve them, then add medicines to their stock and set quantities.
- Customers search medicines by name, city, pincode or distance (GPS + Haversine formula). They see the stock status and when it was last updated.
- Customers can send an "availability request" to a pharmacy. The pharmacy confirms or declines it, and both sides get in-app notifications.
- Admins approve pharmacies, manage the medicine catalogue and watch all requests.
- Only **approved** pharmacies show up in public search. A banner says stock is pharmacy-reported, not guaranteed and not medical advice (`templates/base.html:42-48`).

## 2. Structure

| Part | What it does |
|---|---|
| `config/settings.py`, `config/urls.py` | Project settings (reads `.env`), main URL routes |
| `accounts/` | Custom `User` model with `role`; register, login, logout, profile, notifications; role decorators (`decorators.py`) |
| `pharmacies/` | `Pharmacy` model (owner, address, lat/lng, `is_approved`); nearby search + distance (`services.py`); admin approval pages |
| `medicines/` | `Medicine` catalogue model; public medicine search (`services.py`); admin add/edit; `seed_data` demo command |
| `inventory/` | `Inventory` model (pharmacy + medicine + quantity + status + `updated_at`); pharmacy stock add/edit/delete |
| `requests_app/` | `AvailabilityRequest` (customer asks a pharmacy) and `Notification` models |
| `dashboard/` | Home page plus one dashboard per role (no models) |
| `templates/` | HTML pages (Bootstrap, Leaflet maps, Chart.js loaded from CDNs) |
| `tests/` | 10 test files |
| `docs/` | About 60 generated reports (not needed to understand the code) |
| `build.sh`, `render.yaml`, `Procfile` | Deployment to Render (gunicorn + PostgreSQL) |

Pattern: **views** read the request → **services.py** do the logic and queries → **templates** show the result.

## 3. How to start it (from reading only, LIKELY)

1. Python **3.11** (only stated in `render.yaml:35`). Create a venv and activate it.
2. `pip install -r requirements.txt`
3. Create `.env` with `DEBUG=True`. **Do not copy `.env.example` as it is.** It has `DEBUG=False` and a Postgres `DATABASE_URL`, so the app would ask for Postgres and HTTPS locally. With no `.env`, the app falls back to SQLite.
4. `python manage.py migrate`
5. `python manage.py seed_data`: demo data. Login is `admin / admin123`, and customers and pharmacies use `password123`.
6. `python manage.py runserver` → http://127.0.0.1:8000
7. Tests: `python manage.py test tests`

**Missing:**
- No README or setup guide in the root.
- Python version not stated for local use.
- No exact version pins (lock file).
- `.env.example` is set up for production, not local use.
- `db.sqlite3` is shipped with the code, so it may already contain users and data.

## 4. Is it current and safe

**Versions** (`requirements.txt`): Django `>=5.2,<6.0` (5.2 is an LTS release that still gets security fixes), Pillow, python-dotenv, gunicorn, whitenoise, dj-database-url, psycopg2-binary. All are **ranges, not pinned**, so two installs can get different versions. Chart.js is loaded **without a version** (`templates/base.html:277`, `cdn.jsdelivr.net/npm/chart.js`), so a new major version could break the charts.

**Security:**
- IN CODE: a hardcoded fallback `SECRET_KEY` (`config/settings.py:15-18`).
- IN CODE: `DEBUG` defaults to **True** (`config/settings.py:20`).
- IN CODE: `ALLOWED_HOSTS` defaults to `*` (`config/settings.py:22`).
- So if the env vars are missing on a server, the site runs insecurely. `render.yaml` sets them, so it is fine on Render.
- IN CODE: the demo command creates the superuser `admin / admin123` and **resets it on every run**, with no DEBUG check (`medicines/management/commands/seed_data.py:19-31`).
- Good: the CSRF middleware is on, and every POST form has `{% csrf_token %}`. Production uses secure cookies and HSTS. Maps get their data via `json_script` (no XSS). Login uses a safe `next` redirect check (`accounts/views.py:86`).
- No suspicious code found: no `eval`, `exec`, `subprocess`, `pickle` or hidden network calls in the app code.

## 5. Top bugs and risks (most important first)

**Checked and OK: pharmacy A cannot edit pharmacy B's stock.** Edit and delete look up the item with `pharmacy=<my pharmacy>` and return 404 for anything else (`inventory/views.py:105-109`, `:138-142`). Add always uses the owner's own pharmacy (`inventory/views.py:67,79`). Request replies are scoped the same way (`requests_app/views.py:160-164`).

| # | Severity | Problem | Where | One-line fix |
|---|---|---|---|---|
| 1 | **High** | Insecure defaults: secret key fallback, DEBUG=True, hosts `*` | IN CODE `config/settings.py:15-22` | Default `DEBUG` to False and raise an error if `SECRET_KEY` is not set in production. |
| 2 | **High** | `seed_data` creates and resets the superuser `admin/admin123`; one run on the live database creates a known login | IN CODE `medicines/management/commands/seed_data.py:19-31` | Refuse to run when `DEBUG` is False, or read the password from an env var. |
| 3 | **Medium** | Search lists **Out of Stock first**: `order_by('-availability_status')` sorts the text in reverse (O > L > I) | IN CODE `medicines/services.py:68`, `:179` | Sort by an explicit rank (`Case/When`: IN=0, LOW=1, OUT=2). |
| 4 | **Medium** | Wording suggests guaranteed or checked stock ("Live Stock", "Real-time Stock", "Verified Fresh"). This contradicts the disclaimer banner. | IN CODE `templates/base.html:224`, `templates/pharmacies/discovery.html:177`, `inventory/models.py:99`, `templates/inventory/list.html:149`, `templates/home.html:13` | Say "Pharmacy-reported · last updated X ago" everywhere. |
| 5 | **Medium** | An approved pharmacy can change its name, address and map location with no new admin check | IN CODE `accounts/forms.py:192-215`, `pharmacies/forms.py:7-16` (saved in `accounts/views.py:118-125`, `pharmacies/views.py:102-105`) | Set `is_approved=False` when those fields change, or make them read-only. |
| 6 | **Low** | Logout works with a GET link, so another site can log users out. Login has no limit on attempts, so passwords can be brute-forced. | IN CODE `accounts/views.py:95-102`, `templates/base.html:159`; brute force LIKELY | Make logout a POST form; add login rate limiting (e.g. django-axes). |
| 7 | **Low** | Raw error text is shown to users | IN CODE `accounts/views.py:63`, `requests_app/views.py:183` | Show a generic message and keep details in the log. |

Small stock note: the status label says "Low Stock (< 10 units)" (`inventory/models.py:11`), but the code marks exactly 10 units as LOW (`inventory/models.py:54-57`). Fix the label to "1–10".

## 6. Learning path

**Read in this order:**
1. `config/settings.py`, `config/urls.py`
2. `accounts/models.py`, `accounts/decorators.py`
3. `pharmacies/models.py`, `medicines/models.py`, `inventory/models.py`, `requests_app/models.py`
4. `inventory/views.py` + `inventory/services.py` (stock management)
5. `medicines/views.py` + `medicines/services.py` (customer search)
6. `pharmacies/services.py` (distance, approval)
7. `requests_app/views.py` + `services.py`, then `dashboard/`
8. `templates/base.html`, `templates/medicines/search.html`
9. `medicines/management/commands/seed_data.py`, then one test file, e.g. `tests/test_security.py`

**8 questions to answer:**
1. What are the three user roles, and where is a user's role stored?
2. How does the code stop pharmacy A from editing pharmacy B's stock?
3. When is an item "In Stock", "Low Stock" or "Out of Stock", and where is that decided?
4. Why does an unapproved pharmacy not appear in search? Which line filters it out?
5. What does `updated_at` (`auto_now=True`) do, and how does the page use it to show freshness?
6. How is the distance to a pharmacy calculated, and what happens if a pharmacy has no coordinates?
7. What happens, step by step, when a customer sends an availability request?
8. What changes between local (`DEBUG=True`) and production (`DEBUG=False`) in `settings.py`?

---

## Additional findings (second pass)

Second read-only pass (2026-11-22). I read every app, the templates, tests, settings and deployment files, and the 67 files in `docs/`. No code was changed. Django is not installed here, so no tests or management commands were run. The only thing "run" was reading `db.sqlite3` in read-only mode. The bugs already in sections 4–5 are not repeated.

**IN CODE** = seen at the file:line given. **LIKELY** = inferred from the code but not proven by running it.

**Correction to section 4:** "Maps get their data via `json_script` (no XSS)" is not fully true. `json_script` makes the data safe to carry into the page, but the JavaScript then puts it into popup HTML without escaping it. See N1.

### High

| ID | Where | What is wrong | Why it matters | Suggested fix | Source | Status |
|---|---|---|---|---|---|---|
| N1 | `templates/pharmacies/detail.html:152`, `templates/medicines/detail.html:169`, `templates/pharmacies/discovery.html:316-332` and `:409-417`, `templates/medicines/search.html:397-410` and `:487-489` | **Stored XSS in the Leaflet map popups.** Pharmacy name, address and phone are inserted raw into popup HTML with template literals (`bindPopup(\`<strong>${p.name}</strong>…\`)`, `setContent(...)`). The `escapejs` → `showOnMap()` path decodes back to raw HTML too. The pharmacy owner controls these fields (`accounts/forms.py:112-122`, `pharmacies/forms.py:7-16`). | A person registers a pharmacy named e.g. `<img src=x onerror=…>`. Admins can open the detail page of an **unapproved** pharmacy (`pharmacies/services.py:245-248`), so the script runs in the admin's session, and it can approve itself or use `/admin/`. After approval it also runs for every visitor who opens the map. | Build popups with DOM nodes and `textContent`, or escape the values with a small `escapeHtml()` before inserting them. Also validate the fields on the server. | code review; docs claiming "XSS safe" are wrong (SECURITY_FINAL_REVIEW, ADMIN_SECURITY_REVIEW, LOCATION_DISCOVERY_REPORT) | IN CODE |
| N2 | `templates/base.html:242-244`, `templates/home.html:264-278`, `templates/accounts/login.html:66-72` | **Demo logins, including `admin / admin123`, are printed on every page** (footer), on the home page and on the login page. There is no `DEBUG` or demo-mode check. | Together with known issue #2 (seed_data), anyone who visits a deployed site where `seed_data` was ever run gets a superuser login, which also opens `/admin/`. Even without seed data, it tells attackers which usernames to try. | Show the block only when `settings.DEBUG` (or an explicit `DEMO_MODE` env var) is on. | code review; TECHNICAL_DEBT_REPORT SEC-04, PROJECT_BASELINE_AUDIT | IN CODE |

### Medium

| ID | Where | What is wrong | Why it matters | Suggested fix | Source | Status |
|---|---|---|---|---|---|---|
| N3 | `requests_app/services.py:85-93`, `requests_app/views.py:166`, `templates/requests/pharmacy_inbox.html:88-93` | A pharmacy can **answer the same request again and again**. Only CANCELLED is blocked, so CONFIRMED can be flipped to UNAVAILABLE (and back) at any time. The inbox shows "Respond" on every row that is not cancelled. | Each change sends the customer a new notification. A customer who saw "Confirmed" may travel for nothing. The docs describe CONFIRMED and UNAVAILABLE as final states. | Allow a response only while the status is PENDING, or keep a history of changes. | code review; PHARMACY_REQUEST_MANAGEMENT, CUSTOMER_REQUEST_TRACKING, CURRENT_ARCHITECTURE (wrong claim) | IN CODE |
| N4 | `requests_app/services.py:78-93` vs `:113-116` | **Lost update between cancel and respond.** Respond reads the row, checks `status != 'CANCELLED'`, then calls a full `save()` with no lock or transaction. Cancel saves only `status`. | If the customer cancels between the pharmacy's check and its save, the CANCELLED status is overwritten with CONFIRMED or UNAVAILABLE. | `transaction.atomic()` + `select_for_update()`, or a conditional `filter(pk=…, status='PENDING').update(...)`. | code review | pattern IN CODE; race LIKELY |
| N5 | `pharmacies/services.py:216-226`, `pharmacies/views.py:163-169` | **Approval is a toggle, not a set.** Each POST flips `is_approved`. | A double click, or two admins approving at the same time, leaves the pharmacy **un**approved, and the owner gets both "approved" and "revoked" notifications. The message also reads "has been revoked approval". | Send the wanted state (`approve` / `revoke`) and set it. Do nothing if it is already in that state. | code review | IN CODE |
| N6 | `config/settings.py:173-177`, `.env.example:46-53`, `render.yaml:19-37` | **Password reset email cannot work in production.** Settings only read `EMAIL_BACKEND` (default: console). `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_USE_TLS`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD` and `DEFAULT_FROM_EMAIL` are listed in `.env.example` but never read. `render.yaml` sets none of them. | Users see "email sent" (`password_reset_done`), but the email only goes to the server log. Setting the documented env vars does nothing. | Read all the EMAIL_* settings and `DEFAULT_FROM_EMAIL` from env, and set them in `render.yaml`. | code review; ENVIRONMENT_VARIABLES_GUIDE, PASSWORD_MANAGEMENT_REPORT, ENVIRONMENT_AUDIT | IN CODE |
| N7 | `medicines/services.py:67-69`, `:112-132`, `:137`; `pharmacies/services.py:117`, `:169-181`, `:186` | Public search and pharmacy discovery **load every matching row into a Python list**, compute distances in Python, then paginate the list. Map pins are built from *all* results, not just the current page. An empty search (`/medicines/search/`) returns every stock row of every approved pharmacy. | Each anonymous request reads the whole inventory table and sends every row as a map pin in the HTML. This gets slow quickly as data grows, and it is easy to abuse. | Paginate in the database. Filter by distance with a bounding box (lat/lng range) before running Haversine. Limit map pins to the current page or a fixed maximum. | code review; TECHNICAL_DEBT_REPORT PERF-01, DATABASE_PERFORMANCE_TEST_REPORT | IN CODE |
| N8 | `accounts/forms.py:120-121`, `:203-204`; `pharmacies/forms.py:14-15`; `pharmacies/models.py:26-39` | **No range check on latitude/longitude** in any of the 3 pharmacy forms. `DecimalField(9,6)` accepts values like 450.0. The detail-page map pins test truthiness (`if p.latitude and p.longitude`, `pharmacies/services.py:253`, `medicines/services.py:184`), not `is_valid_coordinate()`. | Invalid coordinates are saved silently. The pharmacy then gets no distance and drops out of every radius search, while the detail map still tries to draw it. A real coordinate of exactly 0 is dropped. | Add `MinValueValidator`/`MaxValueValidator` (±90 / ±180) on the model, and use `is_valid_coordinate()` everywhere pins are built. | code review; TECHNICAL_DEBT_REPORT DATA-01, PROJECT_BASELINE_AUDIT | IN CODE |
| N9 | `requests_app/views.py:24-49`, `requests_app/services.py:23-36` | **No limit and no duplicate check on availability requests.** The view also does not check that the pharmacy actually lists that medicine. Any medicine id works. | One customer (or a script) can send unlimited requests and notifications to a pharmacy, including for medicines it does not stock. | Block a second PENDING request for the same customer+pharmacy+medicine, require an `Inventory` row, and add a simple per-user rate limit. | code review; TECHNICAL_DEBT_REPORT SEC-03, PROJECT_BASELINE_AUDIT | IN CODE |
| N10 | `templates/home.html:29` | The home page hero search has a "City or Pincode…" box, but the input is named `city`. The search filters `pharmacy__city__icontains` with it (`medicines/services.py:58-59`). | Typing a pincode on the home page always gives "no results". This is the first search box people use in a demo. | Detect digits and send them as `pincode`, or add a separate pincode field. | docs/LANDING_PAGE_IMPLEMENTATION_REPORT (wrong claim), confirmed in code | IN CODE |
| N11 | `pharmacies/models.py:5-9`, `pharmacies/services.py:202-208` | `Pharmacy.owner` is a ForeignKey (one user can own many pharmacies), but every owner view uses `Pharmacy.objects.filter(owner=user).first()`. | If an admin adds a second pharmacy for an owner (possible in `/admin/`), only the newest one can be managed. Requests to the other one are never visible to its owner. | Make it a `OneToOneField`, or let the owner choose a pharmacy. | docs/PROJECT_BASELINE_AUDIT, TECHNICAL_DEBT_REPORT ARCH-01 | IN CODE |

### Low

| ID | Where | What is wrong | Why it matters | Suggested fix | Source | Status |
|---|---|---|---|---|---|---|
| N12 | `templates/medicines/search.html:494-496` | Leftover `}` `}` `</script>` after the real closing `</script>` (line 493). | The two braces show up as visible text at the bottom of the search page. | Delete lines 494-496. | code review | IN CODE |
| N13 | `templates/base.html:233` | The footer link "Store Inventory Directory" points to `search_medicines` instead of `pharmacy_discovery`. | Wrong page. | Use `{% url 'pharmacy_discovery' %}`. | code review | IN CODE |
| N14 | `medicines/services.py:62`, `pharmacies/services.py:115` | The pincode filter uses `icontains`, so "50" or "500" matches many pincodes. | Pincode search returns pharmacies from other areas. | Use an exact match (`pincode=…`) or `startswith`. | code review | IN CODE |
| N15 | `pharmacies/admin.py:11-19` | Django-admin bulk approve/revoke uses `queryset.update()`. No owner notification and no log, unlike the portal toggle (`pharmacies/services.py:222-231`). | Owners are not told. There is no audit trail. | Call the service for each pharmacy, or create the notifications in the action. | code review; PHARMACY_GOVERNANCE_DOCUMENTATION | IN CODE |
| N16 | `accounts/decorators.py:5-39`, `accounts/models.py:29-31`, `dashboard/views.py:36-40` | Role checks are looser than they look. (a) `customer_required` and `pharmacy_required` also let admins in, and `is_admin_user` is true for **any `is_staff` user**, so a staff account with no Django permissions gets the full admin portal (approve pharmacies, see all users' emails and phones). (b) `customer_dashboard_view` only has `@login_required`. (c) The role decorators redirect to `login` without `?next=`, so users lose the page they wanted. | Wider access than intended, and worse UX. Several docs say each decorator admits only its own role. | Do not treat `is_staff` as app admin, or document it. Use `@customer_required` on the customer dashboard. Use `redirect_to_login(request.get_full_path())`. | code review; ROLE_PERMISSION_MATRIX, SECURITY_FINAL_REVIEW (wrong claims) | IN CODE |
| N17 | `config/settings.py:121`, `dashboard/services.py:62` | `TIME_ZONE='UTC'` and no per-user time zone. The greeting and every "Reported: <date>" stamp are in UTC for Indian users (UTC+5:30). | "Good morning" in the afternoon. Times are 5.5 hours off. | Set `TIME_ZONE='Asia/Kolkata'` (data stays UTC because `USE_TZ=True`). | code review; CUSTOMER_DASHBOARD_REPORT (wrong claim) | IN CODE |
| N18 | `dashboard/services.py:151-154`, `pharmacies/views.py:126-127` | "Pending approvals" means `is_approved=False`, which also includes **revoked** pharmacies. | The admin queue mixes new sign-ups with revoked pharmacies. | Add a status field (pending / approved / revoked). | code review | IN CODE |
| N19 | `requests_app/views.py:27` (the only `is_approved` check), `inventory/views.py:20-152`, `requests_app/views.py:108-191` | A revoked pharmacy can still manage stock and answer old requests. Its customers' PENDING requests stay pending forever, and they are not told. | Confusing state after a revoke. | On revoke, notify affected customers and close or cancel open requests. Decide whether a revoked pharmacy can still respond. | docs/ROLE_PERMISSION_MATRIX (via agent check), confirmed in code | IN CODE |
| N20 | `inventory/models.py:67-73` vs `:76-93`; `templates/medicines/search.html:232-235` vs `templates/inventory/list.html:147` | Two freshness rules exist side by side. Public pages warn at >24h (`is_stale`). Pharmacy pages and map pins use 3 tiers (STALE only at >48h). | Users see different "stale" meanings, and the docs contradict each other. | Use one rule (e.g. `freshness_tier`) everywhere. | docs/STOCK_MONITORING_REPORT, PHARMACY_SEARCH_DOCUMENTATION | IN CODE |
| N21 | `inventory/services.py:76-79` | "Add to inventory" for a medicine that is already listed **replaces** the quantity instead of adding to it. The message says so, but SERVICE_LAYER_DOCUMENTATION and BACKEND_ARCHITECTURE_REPORT say it "increments". | Owners may expect +N. | Decide which behaviour is wanted, and match the label and docs. | docs (wrong claim), confirmed in code | IN CODE |
| N22 | `accounts/services.py:103-105` | The "account inactive" branch never runs. Django's `ModelBackend` already returns `None` for inactive users, so they see "Invalid username or password". | Dead code. Inactive users get a misleading message. | Remove it, or use `AllowAllUsersModelBackend` and keep the check. | code review | IN CODE (Django behaviour LIKELY) |
| N23 | `accounts/forms.py:24`, `:102` | The password fields say `min_length=6`, but `MinimumLengthValidator` needs 8. | Mixed error messages. | Use 8, or remove `min_length`. | code review | IN CODE |
| N24 | `accounts/services.py:25-40`, `pharmacies/services.py:216-226`, `requests_app/services.py:23-36`, `:91-100` | Only pharmacy registration uses `transaction.atomic`. Customer registration + welcome notification, toggle + notification, and request create/respond + notification are separate writes. | A failure halfway leaves half-done data, e.g. a user is created but the page shows an error. | Wrap each service in `transaction.atomic()`. | code review; ADMIN_WORKFLOW_TEST_REPORT, SERVICE_LAYER_DOCUMENTATION (wrong "atomic" claims) | IN CODE |
| N25 | `accounts/forms.py:43-44`, `:49-50`, `:137-138`, `:143-144` | Registration says "A user with this email address already exists" / "This username is already taken". | Anyone can find out whether an email is registered. | Accept this for a demo, or use a generic message and rate-limit. | code review | IN CODE |
| N26 | `templates/pharmacies/discovery.html:160`, `templates/pharmacies/detail.html:14`, `pharmacies/services.py:108` | The licence/registration number is shown on public pages, and the public search matches on it. | It exposes internal data, which could be used to impersonate a pharmacy during registration. | Show it only to the owner and admins. Remove it from public search. | code review | IN CODE |
| N27 | `accounts/services.py:42` | The email address is written to the log at registration. CODE_QUALITY_REPORT claims there is no PII in the logs. | Personal data ends up in hosting logs. | Log only the username or id. | docs/CODE_QUALITY_REPORT (wrong claim), confirmed in code | IN CODE |
| N28 | `medicines/models.py:58-65` | No unique constraint on Medicine (name + strength + dosage form). ROLE_PERMISSION_MATRIX claims there is one. | Duplicate catalogue entries split stock across two records. | Add a `UniqueConstraint`. Clean up existing duplicates first. | docs/PROJECT_BASELINE_AUDIT, TECHNICAL_DEBT_REPORT DATA-02 | IN CODE |
| N29 | `requests_app/models.py:20-29` | `pharmacy` and `medicine` on AvailabilityRequest use `CASCADE`. | Deleting a medicine or pharmacy in `/admin/` silently deletes all customers' request history. | Use `PROTECT`, or a soft-delete/archive flag. | code review | IN CODE |
| N30 | `tests/test_admin_portal.py:102-113` | The fixture calls `Inventory.objects.create(..., price=10.00)`. `Inventory` has no `price` field, so it always raises. The bare `except Exception` then sets `cls.inventory` to `.first()` = `None`. | That inventory row is never created, and the error is hidden. Tests in this class run without the stock they appear to set up. | Remove `price=` and the try/except. | code review | IN CODE |
| N31 | `tests/test_discovery.py:297-320` | `test_inventory_freshness_stale_detection` says it checks the stale badge on the search page. It only checks status 200 and `assertNotContains(..., "Unapproved Drugs")` on an unrelated search. | It passes even if the stale badge is broken. | `assertContains(resp, "Reported &gt;24h ago")` on the `StaleMed` search. | code review | IN CODE |
| N32 | `tests/test_security.py:276-285` | The logout test uses `self.client.get(reverse('logout'))`. | It locks in the GET logout behaviour (known #6). Fixing logout to POST will break this test. | Change it to POST when logout is fixed, and add a test that GET returns 405. | code review | IN CODE |
| N33 | (no test) | No test covers popup escaping (N1), re-responding to answered requests (N3), the search status order (known #3), or the home pincode box (N10). | These bugs went unnoticed. | Add regression tests with the fixes. | code review | IN CODE (absence checked by grep) |
| N34 | `medicines/management/commands/seed_data.py:290-296`, `:357-368` | Every run re-saves all stock rows (so all show "Verified Fresh"), and it adds the 3 demo notifications again. | Stale badges can never be demoed. Notifications pile up as duplicates. | Use `get_or_create` for notifications. Optionally backdate some `updated_at` values with `.update()`. | code review | IN CODE |
| N35 | `db.sqlite3` (read in read-only mode) | It confirms the "may contain data" note in section 3: 11 users including a superuser `admin`, 6 pharmacies and 69 stock rows. `.gitignore:3-4` ignores it, but it is in the project folder. | Shipped password hashes and a ready superuser. | Delete it from the submission and rebuild it with `migrate` + `seed_data`. | code review | IN CODE |
| N36 | `config/settings.py:131-140` | With `DEBUG=False`, static files use `CompressedManifestStaticFilesStorage`. | Running locally or running tests with `DEBUG=False` (e.g. after copying `.env.example`) without `collectstatic` makes every `{% static %}` raise "Missing staticfiles manifest entry". | Document it, or use the manifest storage only when `DATABASE_URL` / a production flag is set. | code review | LIKELY |
| N37 | `render.yaml:27` | `CSRF_TRUSTED_ORIGINS` in the production blueprint includes `http://localhost:8000` and the wildcard `https://*.onrender.com`. | The wildcard trusts every other Render app's subdomain for CSRF origin checks. | List only the real site URL. | docs/ENVIRONMENT_AUDIT, PRODUCTION_SECURITY_CHECKLIST | IN CODE |
| N38 | `templates/base.html:17`, `:20`, `:270` | Bootstrap CSS/JS and Bootstrap Icons come from jsDelivr with no `integrity` hash (Leaflet has one, `:23-24`, `:273-274`). | If the CDN is compromised, script runs on every page. | Add SRI hashes, or serve the files locally. | code review | IN CODE |
| N39 | `accounts/context_processors.py:6`, `dashboard/services.py:59`, `accounts/views.py:155`; `templates/medicines/detail.html:67`, `templates/pharmacies/detail.html:65`, `pharmacies/services.py:250` | Small query waste. The unread count runs on every request and is computed again on two pages. `{{ qs.count }}` is used twice per template (an extra COUNT each time). The pharmacy detail stock list is not paginated. | Minor slowdowns that grow with data. | Reuse the processor value, use `|length` after evaluating, and paginate the pharmacy stock. | code review; TECHNICAL_DEBT_REPORT PERF-03 | IN CODE |
| N40 | `accounts/services.py:39` | The welcome notification promises "real-time stock updates". | Another place with the wording from known #4 (not in that list). | Use the same "pharmacy-reported" wording. | code review | IN CODE |
| N41 | `requirements.txt:2` | Pillow is installed but there is no `ImageField` anywhere. | An extra dependency with no use. | Remove it. | docs/DEPENDENCY_AUDIT | IN CODE |
| N42 | project root | There is no `.git` folder. GIT_BACKUP_STRATEGY mentions `scripts/backup_database.py` and `backups/`, which do not exist. `render.yaml:8` uses `plan: free` for Postgres, while DATABASE_BACKUP_AND_RECOVERY only describes backups on paid plans. | No history and no backups. | `git init` and commit. Note that free-plan Postgres has no backups. | docs/GIT_BACKUP_STRATEGY, DATABASE_BACKUP_AND_RECOVERY | IN CODE |

### Issues from docs/ that are still open (confirmed in code)

- Owner is a FK but used as 1:1 → N11 (PROJECT_BASELINE_AUDIT, TECHNICAL_DEBT ARCH-01)
- No coordinate range validation → N8 (TECHNICAL_DEBT DATA-01, PROJECT_BASELINE_AUDIT)
- Search loads all rows into memory → N7 (TECHNICAL_DEBT PERF-01)
- No medicine uniqueness → N28 (TECHNICAL_DEBT DATA-02)
- No request rate limit → N9 (TECHNICAL_DEBT SEC-03)
- Demo credentials on public pages → N2 (TECHNICAL_DEBT SEC-04)
- Email env vars not read, so reset emails are not sent → N6 (ENVIRONMENT_VARIABLES_GUIDE, PASSWORD_MANAGEMENT_REPORT)
- Unread-count query on every request → N39 (TECHNICAL_DEBT PERF-03)
- No medicine delete/archive route (`medicines/urls.py:4-10`) (TECHNICAL_DEBT FEAT-01)
- Phone numbers not validated (`accounts/models.py:13`, `pharmacies/models.py:25`) (TECHNICAL_DEBT DATA-03)
- Medicine detail page shows no distances (`medicines/services.py:171-196`) (TECHNICAL_DEBT UX-01)
- Pillow unused → N41 (DEPENDENCY_AUDIT)
- Django-admin bulk actions skip notifications → N15 (PHARMACY_GOVERNANCE)
- No approval audit trail or rejection reason (`pharmacies/services.py:228` only logs) (ADMIN_SECURITY_REVIEW)
- No git and no backups → N42 (GIT_BACKUP_STRATEGY)
- The known items that docs call "fixed" are **not** fixed: logout is still GET (CUSTOMER_WORKFLOW_TEST_REPORT says POST), the SECRET_KEY fallback is still there (PRODUCTION_SECURITY_CHECKLIST says none), and DEBUG/ALLOWED_HOSTS defaults are still unsafe (FINAL_QA_AUDIT_REPORT BUG-01 calls them "safe").

**Total: 16 docs/ issues still open** (15 items above plus the "claimed fixed but not" group).

### Issues from docs/ that are already fixed or wrong

**Fixed in code:**
- State changes via GET: toggle, cancel and mark-read now use `@require_POST` (`pharmacies/views.py:164`, `requests_app/views.py:195`, `accounts/views.py:188,197`). Logout is the only one left.
- Registration skipped the password validators: now enforced (`accounts/forms.py:60-69`, `:160-169`).
- Duplicate email on profile edit is blocked (`accounts/forms.py:185-189`).
- Missing pagination: added on all list views.
- Repeated count queries: replaced by single aggregates (`inventory/services.py:18-23`, `requests_app/services.py:50-56`, `dashboard/services.py:46-52`).
- Haversine domain error: clamped (`pharmacies/services.py:63`).
- Notifications were auto-marked read on view: no longer.
- `load_dotenv`, security headers, `DATABASE_URL` switch and gunicorn/whitenoise are all in place. DEPENDENCY_AUDIT and ENVIRONMENT_AUDIT are out of date.
- All 15 named indexes exist in the models and migrations.

**Wrong or outdated in the docs:**
- **Test counts:**
  - The docs give 17 / 29 / 43 / 58 / 73 / 86 / 116 / 131 / 136. The code has **136** test functions (counted, not run).
  - FINAL_END_TO_END_QA_REPORT's per-file counts are wrong.
- **Template counts:** the docs say 16 / 22. There are 35.
- **URLs:**
  - `/dashboard/admin/` → `/dashboard/admin-portal/`
  - `/requests/inbox/` → `/requests/pharmacy-inbox/`
  - `/pharmacies/discovery/` → `/pharmacies/`
  - `manage/approval/<id>/` and `admin/<id>/toggle/` → `manage/<pk>/toggle-approval/`
  - `/pharmacies/register/` → `/accounts/register/pharmacy/`
  - `/accounts/password-reset-complete/` → `/accounts/password-reset/complete/`
- **Pharmacy owner relation:** ER_DIAGRAM and DATABASE_ARCHITECTURE describe a 1:1 relation with `related_name='pharmacy'`. The code has a FK with `related_name='pharmacies'`.
- **ROLE_PERMISSION_MATRIX:**
  - It says admins are denied on customer and pharmacy pages; they are allowed.
  - It says an unapproved pharmacy page returns 404; it redirects instead.
  - It says inventory delete is `@require_POST`; it is not, and GET shows a confirm page.
  - It lists medicine catalogue routes that do not exist.
- **XSS-safe claims** (SECURITY_FINAL_REVIEW, ADMIN_SECURITY_REVIEW, LOCATION_DISCOVERY_REPORT) are wrong (N1).
- **Request states:** CONFIRMED and UNAVAILABLE are described as final (CURRENT_ARCHITECTURE, PHARMACY_REQUEST_MANAGEMENT). They are not (N3).
- **Service docs:**
  - "atomic" `register_customer` and "increments" stock are wrong (N21, N24).
  - The return types are out of date.
  - "100% in services" is false: the admin list views query the database directly.
- **Search and freshness:**
  - PHARMACY_SEARCH_DOCUMENTATION says medicine search sorts by distance by default and has name/newest options. It only has "" and "distance" (`medicines/views.py:26`).
  - The stale badge text is ">24h", not ">48h".
- **Haversine:**
  - HAVERSINE_IMPLEMENTATION's sample distances (6.71 km, 501.50 km) do not match the code's formula (6.69, 499.99).
  - The `delta=0.5` tolerance in `tests/test_location_discovery.py:171` hides the gap.
- **Location privacy:** LOCATION_DISCOVERY says user coordinates are never in the HTML. They are, in `json_script` (`templates/medicines/search.html:354`).
- **Settings defaults:** ENVIRONMENT_VARIABLES_GUIDE says the HSTS default is 0 and SSL redirect is off. With DEBUG=False they are 31536000 and True (`config/settings.py:163-164`).
- **Features that do not exist:** "AJAX search", "caching" and "request-trend charts" (SYSTEM_ARCHITECTURE and the test reports).
- **Color palette:** the colours in IMPLEMENTATION_PLAN and SYSTEM_ARCHITECTURE do not match `static/css/styles.css`.

**Docs that contradict each other:** test totals; template counts; who can approve (superuser only vs the ADMIN-role portal); freshness threshold (24h vs 48h); query-count "before/after" numbers (QUERY_OPTIMIZATION vs ORM_OPTIMIZATION vs BACKEND_ARCHITECTURE); PBKDF2 iterations (600k vs 720k); backup method (a plain file copy is "safe" vs "dangerous").

### Suggested fix order

1. **N1** XSS in map popups, and **N2** hide demo credentials (together with known #1 and #2 settings/seed_data).
2. **N3 + N4** lock the request state: respond only while PENDING, with an atomic conditional update.
3. **N5** set approval instead of toggling it; **N15** route admin bulk actions through the service.
4. **N10, N12, N13** small visible fixes before a demo (home pincode box, stray `} }`, footer link), together with known #3 (search order).
5. **N6** read the EMAIL_* env vars so password reset works on Render.
6. **N8, N28, N11** data integrity: coordinate validators, medicine unique constraint, owner one-to-one.
7. **N9** request duplicate check and rate limit; **N16** tighten role checks.
8. **N7** database-side pagination and bounding-box distance filter.
9. **N30–N33** fix the broken or weak tests and add regression tests for the items above.
10. The remaining Low items, then update or delete the outdated docs in `docs/`.

---

## Fix log

Fixes made on branch `fix/all` (2026-11-22), one commit per phase. As instructed, **no tests were run** and no new tests were written. Existing tests that the fixes would break were updated, but they were not run. Checks that were run: `python manage.py check` (no issues), `python manage.py makemigrations --check` (no changes), and `migrate` on a **copy** of `db.sqlite3` (all 6 new migrations applied; 5 pharmacies became APPROVED, 1 PENDING). The real `db.sqlite3` was not touched.

| Commit | Phase | Findings |
|---|---|---|
| `bf3dcea`, `af04651` (earlier) | Step 0, first N1 pass | `*:Zone.Identifier` ignored and untracked; popup values escaped |
| `ba2c406` (earlier) | Test fixture | N30 |
| Phase 1 | Security | N1 (DOM nodes + `textContent`, `data-*` instead of `escapejs` in `onclick`), N2, known #1, #2, #6, #7, N12, N27, N32, N36, N37, N38 |
| Phase 2 | Requests and approval | N3, N4, N5, N9, N15, N18, N19, N24, N29, known #5 |
| Phase 3 | Data and permissions | N8, N11, N16, N21, N22, N23, N26, N28, phone validation, medicine archive |
| Phase 4 | Search, wording, UX, speed | known #3, #4, N7, N10, N13, N14, N17, N20, N31, N34, N39, N40, "Low Stock (1–10 units)" label |
| Phase 5 | Deployment and cleanup | N6, N41, N35 (documented), N42, README.md, docs/README_DOCS_STATUS.md |

Decisions applied:
- A request can be answered only once, while it is PENDING (conditional `UPDATE ... WHERE status='PENDING'` in `transaction.atomic()`).
- Add-stock keeps "replace quantity". The field is labelled "Set quantity" and the help text says it replaces.
- Registration "already exists" messages are unchanged (N25).
- An approved pharmacy that changes name, address, city, pincode or lat/lng goes back to PENDING (`apply_pharmacy_profile_update`).
- A revoked pharmacy cannot add, edit or delete stock or respond to requests. On revoke, its PENDING requests are cancelled and the customers are notified.
- Login rate limiting: a simple cache-based counter in `accounts/views.py` (5 failed attempts per IP or per username, then blocked for 15 minutes, HTTP 429). No extra dependency. It uses Django's default local-memory cache, so the limit applies per process.
- Approval status: a new `Pharmacy.approval_status` (PENDING / APPROVED / REVOKED). `is_approved` is kept in sync so public filters still work.

New migrations (run `python manage.py migrate` on Render; `build.sh` already does this):
`accounts.0003_alter_user_phone_number`, `inventory.0003_inventory_low_stock_label`, `medicines.0003_medicine_is_active_and_more`, `pharmacies.0003_pharmacy_approval_status` (with data backfill), `pharmacies.0004_alter_pharmacy_latitude_alter_pharmacy_longitude_and_more` (owner becomes OneToOne), `requests_app.0003_availabilityrequest_protect_fks`.

Pre-checks on the current `db.sqlite3` (read-only): no duplicate medicines (N28), no owner with two pharmacies (N11), no coordinates out of range (N8).

## Status of all findings

| ID | Status | Notes |
|---|---|---|
| Known #1 | Fixed | DEBUG defaults to False; `ImproperlyConfigured` if `SECRET_KEY` is missing and DEBUG is off; no `*` host default; local `.env` with `DEBUG=True` still works; local-safe `.env.example` and new `.env.production.example`. |
| Known #2 | Fixed | `seed_data` raises `CommandError` when DEBUG is False. |
| Known #3 | Fixed | Explicit `Case/When` rank (In Stock, Low Stock, Out of Stock) in search and medicine detail. |
| Known #4 | Fixed | "Live Stock", "Real-time", "Verified Fresh" replaced with "Pharmacy-reported · updated X ago" wording. |
| Known #5 | Fixed | Sensitive profile changes send an approved pharmacy back to PENDING, with an owner notification. |
| Known #6 | Fixed | Logout is POST only (form in `base.html`). Login rate limit via the cache (see Fix log). |
| Known #7 | Fixed | Generic messages for users; details go to the log with `logger.exception`. |
| Low Stock label | Fixed | "Low Stock (1–10 units)". |
| N1 | Fixed | `buildPopup()` builds DOM nodes with `textContent` on all 4 map pages; "Pin on Map" uses `data-*` attributes. Other templates checked: no raw pharmacy fields in JS. |
| N2 | Fixed | Demo logins shown only when `settings.DEBUG` is True (base, home, login). |
| N3 | Fixed | Respond only while PENDING; "Respond" hidden for answered requests. |
| N4 | Fixed | Conditional update in `transaction.atomic()` for respond and cancel. |
| N5 | Fixed | Explicit `action=approve|revoke`, idempotent, clearer wording. |
| N6 | Fixed | All `EMAIL_*`, `DEFAULT_FROM_EMAIL` and `SERVER_EMAIL` are read from env; placeholders in `render.yaml`. |
| N7 | Fixed | Database-side filtering, Haversine distance expression, ordering and pagination; bounding box before the distance filter; map pins only for the current page (max 100). An empty search loads one page. |
| N8 | Fixed | Model validators (±90 / ±180) used by all 3 forms; pins use `is_valid_coordinate()`, so 0 is kept. |
| N9 | Fixed | No duplicate PENDING request; an Inventory row is required; per-customer limit of 10 requests per 60 minutes. |
| N10 | Fixed | Digits in the home "City or Pincode" box are used as a pincode (handled in the search views). |
| N11 | Fixed | `Pharmacy.owner` is a `OneToOneField` (`related_name='pharmacy'`); `get_pharmacy_for_user` uses `user.pharmacy`. |
| N12 | Fixed | Stray `} }` removed. |
| N13 | Fixed | Footer link points to `pharmacy_discovery`. |
| N14 | Fixed | Exact pincode match. |
| N15 | Fixed | Django-admin actions call `set_pharmacy_approval`; approval fields are read-only in the admin form. |
| N16 | Fixed | `is_staff` alone no longer means app admin; `@customer_required` on the customer dashboard; decorators use `redirect_to_login` (`?next=`). Admins can still open customer and pharmacy pages (unchanged on purpose). |
| N17 | Fixed | `TIME_ZONE = 'Asia/Kolkata'`. |
| N18 | Fixed | `approval_status` field with data migration; admin queue, filters and dashboard counts use it. |
| N19 | Fixed | On revoke, PENDING requests are cancelled and customers notified; a revoked pharmacy cannot change stock or respond. |
| N20 | Fixed | One rule: `is_stale` is derived from `freshness_tier` (over 24h). |
| N21 | Fixed | "Set quantity" label and help text. The docs that say "increments" are listed in `docs/README_DOCS_STATUS.md` (docs/ files were not edited). |
| N22 | Fixed | Dead inactive-account branch removed. |
| N23 | Fixed | `min_length=8`. |
| N24 | Fixed | `transaction.atomic()` around customer registration, approval, and request create/respond. |
| N25 | Skipped | Decision: keep the "already exists" messages. |
| N26 | Fixed | Licence number shown only to the owner and admins; removed from public search. |
| N27 | Fixed | Registration log line has username and id, no email. |
| N28 | Fixed | Case-insensitive `UniqueConstraint` (name, strength, dosage form). No existing duplicates. |
| N29 | Fixed | `PROTECT` on `AvailabilityRequest.pharmacy` and `.medicine` (migration). |
| N30 | Fixed | Earlier commit `ba2c406`. |
| N31 | Fixed | The stale-badge test also checks that the badge is absent for fresh items and that the fresh wording is absent for the stale item. |
| N32 | Fixed | Logout tests use POST; `test_security` also checks that GET returns 405. |
| N33 | Skipped | Instructions for this pass: no new tests. Regression tests for N1 and N2 already exist (`tests/test_xss_map_popups.py`, `tests/test_demo_logins.py`). N3, known #3 and N10 still have no dedicated test. |
| N34 | Fixed | `get_or_create` for notifications; unchanged stock is not re-saved; some rows backdated (30h / 60h / 72h) to demo the badges. |
| N35 | Skipped (by instruction) | `db.sqlite3` was not deleted. README explains how to rebuild it: back it up, `migrate`, `seed_data`. |
| N36 | Fixed | Manifest storage only when deployed (`DATABASE_URL` set) or `USE_MANIFEST_STATIC=True`; otherwise WhiteNoise serves from the finders. |
| N37 | Fixed | `render.yaml` lists only the real origin (placeholder `https://medifind.onrender.com`). |
| N38 | Fixed | SRI on Bootstrap CSS/JS and Bootstrap Icons; Chart.js pinned to 4.4.1 with SRI. |
| N39 | Fixed | Unread count computed once per request and reused; `|length` instead of a double `.count`; pharmacy detail stock list paginated (20 per page). |
| N40 | Fixed | Welcome notification uses "pharmacy-reported" wording. |
| N41 | Fixed | Pillow removed; all packages pinned to the versions installed in the venv. |
| N42 | Fixed | The project is now in git with history. README notes that free Render Postgres has no backups. |
| docs: phone validation | Fixed | Lenient validator (7–15 digits; `+`, spaces, dashes, brackets) on User and Pharmacy phones and the owner phone. |
| docs: medicine archive | Fixed | `Medicine.is_active`; archived medicines are hidden from public search, the medicine detail page, the add-stock form and new requests. |
| docs: medicine detail distances | Skipped | Not a tiny change. |
| docs: approval audit trail / rejection reason | Open | Only log lines and owner notifications; no stored history or reason. |
| docs: outdated docs | Open | Listed in `docs/README_DOCS_STATUS.md`; no file in `docs/` was edited or deleted. |

## Verification results

Verification on branch `fix/all` (2026-11-22). No new features were added.

**Test suite (`python manage.py test tests`)**

| Run | Tests | Result |
|---|---|---|
| First full run (after the fix phases) | 144 | 142 passed, **2 errors** |
| Final full run (after the fix below + 6 new regression tests) | 150 | **150 passed** |

**Failures found and how they were fixed**
- `test_e2e_workflows.test_02_customer_full_workflow` and `test_features.test_availability_request_workflow` raised `AttributeError: type object 'SimpleLazyObject' has no attribute 'objects'`. **The code was wrong, not the test.** `create_availability_inquiry` locked the customer row with `type(customer).objects`, but in a view `request.user` is a `SimpleLazyObject`, so **every request sent through the website returned HTTP 500** (bug added in Phase 2, N9). Fixed with `get_user_model().objects.select_for_update()` in `requests_app/services.py`. Both tests then passed. No test needed changing.

**New regression tests** (`tests/test_regressions_fix_all.py`): N3 (a second answer is blocked), N4 (a cancelled request cannot be overwritten by a response), N5 (approving twice keeps the pharmacy approved), known #3 (search order In Stock → Low → Out), N10 (digits in the city box become the pincode filter), N9 (a duplicate PENDING request is blocked in the service and in the view). All pass.

**Smoke test (fresh DB copy, real dev server, DEBUG=True)**
- The scratch copy of the database was deleted and rebuilt with `migrate` + `seed_data` (6 pharmacies: 5 approved, 1 pending; 69 stock rows). The project's `db.sqlite3` was not touched.
- The demo script was walked over HTTP against `runserver`, with cookies and CSRF tokens: a visitor searches "Dolo"; the admin logs in and approves the pending pharmacy; logout by POST; `pending_owner` adds Dolo 650 with 25 units; `customer1` searches (Metro Life now appears) and sends a request; the pharmacy confirms, and opening the respond page again redirects (answered once); the customer sees "Confirmed".
- **30/30 steps returned the expected status, and there were no 500 responses or tracebacks in the server log.** Also checked: pharmacy detail 200, medicine detail 200, GET `/accounts/logout/` 405, static JS 200.

**Production-like start (`DEBUG=False`, 80-character SECRET_KEY, ALLOWED_HOSTS and CSRF_TRUSTED_ORIGINS set, `USE_MANIFEST_STATIC=True`)**
- `python manage.py check --deploy`: **no issues (0 warnings)**.
- `collectstatic --no-input`: 128 files copied, 412 post-processed (manifest + compression).
- gunicorn started; with Host `medifind.onrender.com` and `X-Forwarded-Proto: https`: `/`, search, `/pharmacies/` and login returned 200 with hashed static URLs and no demo logins; plain HTTP returned 301 to HTTPS; an unknown Host returned 400.
- Without `SECRET_KEY` (DEBUG=False), the app stops with the clear `ImproperlyConfigured` message. `seed_data` with DEBUG=False stops with a `CommandError`.

**Still open after verification:** the same items as in "Status of all findings" (approval audit trail/rejection reason, medicine-detail distances, outdated `docs/`, N25 by decision). The login rate limit is per process (local-memory cache).

## Third pass findings and fixes

Third pass on branch `fix/pass3` (from `main`, 2026-11-22). Only new issues are listed; nothing from the sections above is repeated.

**How it was checked**
- **Runtime crawl** on a seeded **copy** of the database (the project's `db.sqlite3` was not touched). The Django test client logged in as anonymous, `customer1`, `apollo_owner`, `pending_owner` and `admin`, and sent GET requests to 92 URLs per role (every route in every `urls.py`). For URLs with ids it used real ids, a non-existing id (999999), and rows that belong to another user. Query-string edge cases were covered too: page=0/abc/99999, invalid sort and status, negative or huge radius, radius without coordinates, lat=999, `nan`/`inf`, quotes, `%`, `_`, emoji. Templates were rendered with `string_if_invalid` so undefined variables would show up. Each page was checked for undefined variables, "None"/"Decimal(" shown as text, duplicate HTML ids, POST forms without `csrf_token`, and internal links that do not resolve. Every `{% static %}` path was checked to exist.
- **POST fuzzing:** 1,407 POSTs to every form endpoint. Inputs: empty data, each field missing, empty or whitespace-only values, 10,000-character strings, emoji/unicode, `\x00`, quotes/SQL text, `<script>`, 0, -1, 10, 11, 999999999, 20-digit numbers, `abc`, `1e309`, `nan`, lat/lng 450/-200. Also: marking another user's notification as read, duplicate usernames/emails that differ only by case, a 200-character username, an emoji pincode.
- **Code review** of the fix-phase code: approval status sync, revoke flow, re-approval, atomic blocks, PROTECT, migrations, the rate limiter, notifications, search/pagination, inventory boundaries (0/10/11, exactly 24h/48h), dashboards and charts with empty data, map JavaScript (0 pins, missing map element, geolocation errors), and the settings/`build.sh`/`render.yaml`/WhiteNoise setup.

**Crawl result:** no 500 errors, no template errors, and no leaks of another user's data. Every page that belongs to another user returned 404, and an unapproved pharmacy redirected for the public. All 1,407 POSTs ran without a 500. Marking another user's notification returned 404 and left it unread. Case-only duplicate usernames and emails were rejected.

| ID | Severity | Where | What was wrong | Found by | Status | Commit |
|---|---|---|---|---|---|---|
| P1 | Medium | `accounts/views.py:78` (`_client_ip`), `config/settings.py` (`TRUSTED_PROXY_COUNT`), `render.yaml:38` | The login rate limiter used `REMOTE_ADDR`. Behind Render's proxy every visitor has the proxy's IP, so 5 failed logins by anyone would block **all** logins for 15 minutes. | code | Fixed: the client IP comes from the right-most trusted `X-Forwarded-For` entry when `TRUSTED_PROXY_COUNT > 0` (set to 1 in `render.yaml`). | `ae54334` |
| P2 | Medium | `accounts/views.py:93` (`_login_rate_keys`) | The per-username counter allowed a targeted lockout: anyone could lock a user out from any IP with 5 wrong passwords for that username. | code | Fixed: the account counter is keyed by IP + username (5 attempts), plus a per-IP counter (20 attempts, any username). Trade-off: password guessing spread across many IPs is limited only per IP. | `ae54334` |
| P3 | Low | `accounts/views.py:141` | A successful login deleted both counters, so an attacker could reset the per-IP counter by logging into their own account between guesses. | code | Fixed: success clears only the IP + username counter. | `ae54334` |
| P4 | Low | `requests_app/forms.py:5` | No upper limit on request quantity (999999999 accepted) or on request/response message length (10,000 characters accepted and stored). | crawl (fuzz) | Fixed: quantity ≤ 1000; message and pharmacy response ≤ 1000 characters. | `9f69710` |
| P5 | Low | `accounts/validators.py:29`, `pharmacies/models.py:40` | Pincode accepted any text, e.g. `😀abc`, in all 3 pharmacy forms. Pincode search uses an exact match, so such a pharmacy can never be found by pincode. | crawl (fuzz) | Fixed: 6-digit Indian PIN validator (migration `pharmacies.0005`, validators only, no data change). Existing rows are not changed; an owner with an invalid pincode must correct it on the next profile save. | `9f69710` |
| P6 | Low | `accounts/views.py:26`, `templates/accounts/profile.html` | The pharmacy owner's profile page had two elements with `id="id_phone_number"` (user form and pharmacy form). | crawl (HTML check) | Fixed: the pharmacy form uses `id_pharmacy_*` ids (field names unchanged). | `ae54334` |
| P7 | Low | `pharmacies/services.py:127` (`paginate`) | `?page=0` showed the **last** page on search, discovery and pharmacy detail. | crawl | Fixed: page < 1 shows page 1. The other list views (inventory, inbox, notifications, admin lists) keep Django's default (last page); cosmetic. | `9f69710` |
| P8 | Low | `dashboard/services.py:99` | The pharmacy dashboard "catalogue medicines" count included archived medicines, which the add-stock form does not offer. | code | Fixed: counts active medicines only. | `9f69710` |
| P9 | Low | `render.yaml:14` | Used the deprecated `env: python` key. | code | Fixed: `runtime: python`. Check it on the first Render deploy. | `ae54334` |
| P10 | Low | `accounts/views.py:162` | An anonymous POST to logout showed "You have been logged out safely." | crawl (fuzz) | Fixed: the message is shown only when a user was logged in. | `ae54334` |
| P11 | Low | `accounts/decorators.py` (`customer_required`), `requests_app/views.py:25` | Admins can open the request form and send availability requests to pharmacies. | crawl | Skipped: admins are allowed on customer pages by design (see N16 status); changing this affects several views. | – |
| P12 | Low | `inventory/services.py:95` (`delete_inventory_item`) | Deleting a stock row leaves that medicine's PENDING requests open; the pharmacy can still answer them. | code | Skipped: a behaviour choice, not a crash; auto-cancelling would be a new feature. | – |

Regression tests: `tests/test_regressions_pass3.py` (8 tests, P1–P8). All 8 fail on the code before the fix and pass after it.

Checked and found OK (no change needed): password reset does not crash when SMTP is missing or misconfigured (Django 5.2 catches and logs the error; `EMAIL_TIMEOUT=10`); charts with empty data; maps with 0 pins or no map element; inventory status at 0/10/11 and freshness at exactly 24h/48h; archived medicines rejected by the add-stock form; approval sync for old rows; `build.sh` runs `collectstatic` and `migrate`; gunicorn picks up Render's `$PORT`; `check --deploy` gives no warnings; `collectstatic` works with the manifest storage.

**Test suite:** 150 → 158 tests, **158 passed**, no failures in the full run. `makemigrations --check`: no changes.

**New migration to run on Render:** `pharmacies.0005_pharmacy_pincode_validator` (`build.sh` runs `migrate`). **New env var:** `TRUSTED_PROXY_COUNT=1` (already in `render.yaml` and `.env.production.example`).

## End-to-end browser test results

Branch `test/e2e` (from `main`, 2026-11-22). Real Chromium (Playwright 1.65.2, headless), driven with real clicks and typing.

**Setup**
- Tests are in `e2e/` (not in `tests/`, so `manage.py test tests` stays fast). Dev-only packages are in `requirements-dev.txt` (pytest, playwright, pytest-playwright); `requirements.txt` is unchanged.
- Each run builds a **fresh copy** of the database in a temp directory (`migrate` + `seed_data`) and starts `runserver` on port 8001 with `DEBUG=True` and `DATABASE_URL` pointing at that copy. `db.sqlite3` is never touched.
- Run: `.venv/bin/python -m playwright install chromium`, then `.venv/bin/python -m pytest e2e`. On this WSL machine Chromium needed `libatomic1` and `libasound2`, which were unpacked without sudo into `~/.local/pwlibs` (`conftest.py` adds that folder to `LD_LIBRARY_PATH` if it exists). On a normal machine, `playwright install-deps chromium` does the same.
- Every test records `console.error`, uncaught page errors, failed requests and 4xx/5xx responses. Any of these fails the test, except statuses a test expects on purpose (404 for another user's data, 405 for GET logout, 429 for the login lockout). OpenStreetMap tiles are replaced with a blank PNG, so the tests do not depend on (or load) the public tile server. CDN files (Bootstrap, Leaflet, Chart.js, fonts) are loaded for real.
- Screenshots go to `e2e/screenshots/` (gitignored): `FAILED_<test>_<n>.png` on failure, and `viewport_<width>_<page>.png` for the 375px and 1280px checks. The server log of the run is copied to `e2e/screenshots/server.log`.

**What was covered (68 tests, 7 files)**
1. Visitor (`test_visitor.py`, 15): home counts against the database, disclaimer banner, hero search by name and by a 6-digit pincode; search with each filter (name, category, dosage form, strength, city, pincode, each stock status); In Stock > Low > Out order across all pages and for one medicine at three pharmacies; Reset All, no-results state and its reset button; pagination (Next/Last/First, filters kept); geolocation allowed (mocked location, distance sort, 5 km radius, Clear) and denied (message, no reload); map toggle, pin count = data, click a pin, popup text, "Pin on Map"; medicine detail + map; pharmacy directory + map popup link → pharmacy detail + map; stale badge for 72h-old stock vs fresh; 7 main pages at 375px and 1280px (no horizontal scroll, hamburger menu on mobile).
2. Registration and login (`test_auth.py`, 13): customer registration (valid then login, duplicate username, weak password, mismatched passwords); pharmacy registration (valid → pending, bad pincode, lat 95 / lng -200); login valid, wrong password, 5 wrong then lockout (even with the right password); Sign Out button; full password reset (link read from the console email in the server log, new password, login); profile edit (and invalid phone); change password (old one stops working).
3. Admin (`test_admin.py`, 6): dashboard and Chart.js bar chart; pending queue; Approve double-click plus a second click from a stale tab (stays approved, "already approved", one notification); revoke (pending request cancelled, customer and owner notified, hidden from search); catalogue add, duplicate rejected, edit, archive; users list and all-requests list with search/filter; Django `/admin/` login and the Pharmacies list.
4. Pharmacy owner (`test_pharmacy.py`, 9): dashboard and doughnut chart (seeded pharmacy, and a brand-new pharmacy with no stock); approval notification and bell count; add Dolo 650 with 25 (In Stock), set 10 (Low), 0 (Out), negative blocked, re-add updates, delete; inventory search/filter/sort; inbox confirm and decline with a message, second response blocked ("Answered"); profile edit (phone only stays approved; address → pending and hidden; also via the profile page form); revoked pharmacy cannot add/edit/delete stock or answer requests.
5. Customer (`test_customer.py`, 5): dashboard; search → "Request Availability" (valid, duplicate blocked, quantity 0 and 1001 rejected); My Requests tabs with counts; cancel with the confirm dialog (accepted and dismissed); pharmacy cannot answer the cancelled request; notifications (unread badge, mark one, Unread filter, mark all, another user's notification → 404 and unchanged).
6. Security (`test_security.py`, 19): `<img src=x onerror=window.__xss=1>` as pharmacy name and address on the search page + map popups + Pin on Map, medicine detail map, pharmacy detail map, directory + map + Pin, home page, admin dashboard pending queue, admin pending list (`window.__xss` stays undefined, no `<img>` in popups, no request to `/x`); 12 direct-URL cases across anonymous/customer/pharmacy (redirected with the right message); owner opening another pharmacy's stock edit/delete and request respond → 404; customer at `/admin/` → admin login; GET `/accounts/logout/` → 405 and the session stays.
7. Demo script (`test_00_demo_script.py`, 1): the whole 5-minute script from `MEDIFIND_PRESENTATION.md` section 3, in one browser, logging in and out with the Sign Out button: visitor home + search + map, admin approves Metro Life, `pending_owner` sees the notification and adds Dolo 650 × 25 (In Stock), `customer1` finds Metro Life and requests 2 units with a note, the owner confirms with a message, `customer1` sees "Confirmed Available" and the notification.

**Result of the single full run:** 68 tests, **67 passed, 1 failed** (2 min 4 s). The server log had no tracebacks and no 500s.

Wrong tests found and fixed while writing them (not app bugs): ambiguous locators (two "Find Medicine" links, two alerts, two "All Inquiries" links), a wrong seed medicine name, the transient second Leaflet popup during its fade-out, and the DEBUG 404 page wording. The assumption that the browser blocks quantity 0 was wrong; that turned into E2.

**Real bugs**

| ID | Severity | Page / URL | What is wrong | Console / evidence | Screenshot |
|---|---|---|---|---|---|
| E1 | Low | `/admin/pharmacies/pharmacy/` (any Django admin change list) | Django 5.2's admin script `RelatedObjectLookups.js` registers a `window` `unload` listener. Current Chromium blocks `unload` by default, so every admin list page logs a console error. Upstream Django (6.x) already uses `pagehide`; 5.2.19, the latest 5.2 release, still uses `unload`. | `Permissions policy violation: unload is not allowed in this document. @ http://127.0.0.1:8001/static/admin/js/admin/RelatedObjectLookups.js` | `e2e/screenshots/FAILED_test_django_admin_login_chromium__0.png` |
| E2 | Low | `/requests/create/<pharmacy_id>/<medicine_id>/` | The quantity input is rendered as `<input type="number" … min="0" value="1" … value="1">`. The form sets `min="1"`, but the model's `PositiveIntegerField` overrides it with `min="0"`, and `value` appears twice (invalid HTML). So the browser accepts 0 and has no upper limit; only the server rejects 0 and 1001 (with correct messages). | no console error; found when the browser did not block quantity 0 (`test_request_availability_valid_duplicate_and_bad_quantities`) | – |

Not bugs (checked): latitude/longitude inputs have no `min`/`max`, but the server rejects 95 and -200 with clear messages; no horizontal overflow at 375px on the 7 main pages; no XSS anywhere it was tried.

**Not tested in the browser, and why**
- Real email delivery (console backend only; the reset link was taken from the server log).
- Firefox and WebKit: only Chromium was installed.
- OpenStreetMap tile images (stubbed on purpose); the request rate limit of 10 per hour and the per-IP login limit of 20 (covered by unit tests; hitting them here would affect other tests).
- Production settings (DEBUG=False, WhiteNoise, HTTPS): the run uses `runserver` with DEBUG=True as requested.

### Fixes for the end-to-end findings

| ID | Fix | Test (fails before, passes after) | Commit |
|---|---|---|---|
| E1 | `static/admin/js/admin/RelatedObjectLookups.js` overrides Django's admin file (the project `static/` folder is found first, also by `collectstatic`). It is an exact copy of the Django 5.2.19 file with one change, `'unload'` → `'pagehide'`, the same change upstream Django made in 6.x. Delete the file after upgrading Django. | `tests/test_regressions_e2e.py::AdminUnloadListenerTests`; e2e `test_django_admin_login` | `2211d3a` |
| E2 | `requests_app/forms.py`: the quantity widget no longer sets `min`/`value` in `Meta`; `__init__` sets `min="1"` and `max="1000"`, and the initial value 1 comes from the model default. The input now renders once with `min="1" max="1000" value="1"`, so the browser blocks 0 and 1001; the server checks are unchanged. | `tests/test_regressions_e2e.py::RequestQuantityInputTests`; e2e `test_request_availability_valid_duplicate_and_bad_quantities` now also expects the browser to block 0 and 1001 | `ad222a3` |

**Re-run after the fixes:** the failed e2e test (`test_django_admin_login`) and the changed customer test passed. The full e2e suite was not re-run. Normal suite `manage.py test tests`: **160 tests, all passed** (158 before plus the 2 new regression tests).

## Finishing changes

Branch `feat/finishing` (from `main`, 2026-11-22). Small features and fixes to finish the project before
submission. One commit per item; each item with behaviour has a test that failed before the change
(`tests/test_finishing.py`, 18 tests).

| ID | Change | Test | Commit |
|---|---|---|---|
| F1 | Seeded pending pharmacy renamed to "[DEMO] Metro Life Pharmacy" (the name said "(Pending Review)" even after approval) | `SeedPendingPharmacyNameTests` | `a79c170` |
| F2 | Removed the unused logo SVGs and the media/upload settings (the app has no uploads) | – (deletions; `manage.py check` and related tests) | `74431a5` |
| F3 | Medicine detail page: "Use my location", distance per pharmacy, nearest-first sort, user pin on the map; the search page passes the location on. Closes "medicine detail distances" (previously Skipped) | `MedicineDetailDistanceTests`; e2e `test_medicine_detail_use_my_location` (`513e68f`) | `7953c06` |
| F4 | **Bug found while doing F3:** two `{{ }}` tags were split over two lines, so Django printed them as raw text: the navbar role badge for every logged-in user, and "({{ item.updated_at\|timesince }} ago)" on the medicine detail page | `SplitTemplateTagTests` (also scans every template) | `7cb70f9` |
| F5 | Approval history: new `PharmacyApprovalLog` (migration `pharmacies.0006`) with who, when, from/to status and an optional reason (max 500). Revoke has a reason field; the reason goes into the owner's notification; re-approval after an owner edit is logged too. Shown to the owner and admins on the pharmacy page and read-only in Django admin. The detail badge shows the real status. Closes "approval audit trail / rejection reason" (previously Open) | `ApprovalHistoryTests` | `28b284a` |
| F6 | Deleting a stock row cancels that medicine's PENDING requests at that pharmacy and notifies the customers; the confirm page warns about it. Closes P12 (previously Skipped) | `DeleteStockCancelsRequestsTests` | `41a56e4` |
| F7 | Only customer accounts can send availability requests; admins are redirected. Closes P11 (previously Skipped) | `OnlyCustomersSendRequestsTests` | `b41c3df` |
| F8 | Custom `404.html` (site layout) and standalone `500.html` | `ErrorPageTests` | `efed2d6` |
| F9 | `ruff.toml` and ruff in `requirements-dev.txt` (unused imports were removed earlier in `9a6210b`) | `ruff check .` passes | `b8525cf` |
| F10 | GitHub Actions CI: ruff, `check`, `makemigrations --check`, unit tests, then browser tests (screenshots uploaded on failure) | – (YAML parsed; not run yet, no GitHub remote) | `4cf6dde` |

**Results on `513e68f`:** unit tests 178/178 passed; browser tests 69/69 passed; ruff clean;
`makemigrations --check` no changes. **New migration to run on deploy:** `pharmacies.0006_pharmacyapprovallog`
(`build.sh` runs `migrate`).

**Still open:** login rate limit is per process; no Content-Security-Policy header; N25 kept by decision;
Django 6.x upgrade not done (5.2.19 is the latest 5.2 LTS release).

Docs updated to this state: `README.md`, `docs/*.md`, `MEDIFIND_PRESENTATION.md` (main text).

## Manual testing fixes (M1-M7)

Branch `fix/manual-testing` (from `main`, 2026-11-26). Seven bugs found by manual testing, fixed in one
commit as requested. Tests: `tests/test_manual_testing.py` (19 tests) and the browser test
`e2e/test_pharmacy.py::test_partial_availability_answer`.

| ID | Severity | Bug | Cause | Fix | Test |
|---|---|---|---|---|---|
| M1 | High | OpenStreetMap tiles show 403 "not following the tile usage policy" | Django's default `SECURE_REFERRER_POLICY = 'same-origin'` sends no Referer to `tile.openstreetmap.org` | `SECURE_REFERRER_POLICY = 'strict-origin-when-cross-origin'`; all 4 `L.tileLayer` calls (search, discovery, pharmacy detail, medicine detail) set the same `referrerPolicy` and the full "© OpenStreetMap contributors" attribution with the copyright link | `M1MapTileTests` |
| M2 | Medium | Requests cancelled because stock was deleted (or the pharmacy was revoked) show "Cancelled by Customer" | Every cancel stored only `CANCELLED`, and that status's label was "Cancelled by Customer" | New field `cancel_reason` (`CUSTOMER` / `STOCK_REMOVED` / `PHARMACY_REVOKED`), set by all three cancel paths; `status_label` shows "Cancelled: pharmacy removed this medicine" / "Cancelled: pharmacy is no longer approved". The migration fills the reason for old rows from the automatic note | `M2SystemCancelTests` |
| M3 | Medium | No partial availability | Only CONFIRMED and UNAVAILABLE existed | New status `PARTIAL` ("Partially Available") with `available_quantity` (1 to requested − 1, checked in the form and the service). Third choice in the respond form; answer-once rule unchanged (same conditional update). Customer sees "60 of 100 available"; added to customer tabs, pharmacy inbox, admin monitor filter, dashboards and Django admin; admin "completed" count includes it | `M3PartialAvailabilityTests`, e2e `test_partial_availability_answer` |
| M4 | Low | Cancelled requests still say "Waiting for pharmacist review…" | The response column used that text for every request without a pharmacy note | Text per status: pending → waiting; cancelled → the cancel reason; answered without note → "The pharmacy answered without a note." | `M4StatusTextTests` |
| M5 | Low | "All (N)" / "All Users (N)" showed the filtered count | The button used `paginator.count` of the filtered list | Views pass `all_count` (all pharmacies / all non-admin users / all requests) | `M5AllCountTests` |
| M6 | Low | The owner's "new request" notification stays unread | Notifications had no link to the request | New optional FK `Notification.request` (SET_NULL); opening the respond page or answering marks the owner's notifications for that request read. Notifications created before this change have no link and stay as they are | `M6OwnerNotificationReadTests`, e2e `test_partial_availability_answer` |
| M7 | Trivial | `docs/DATABASE_ARCHITECTURE.md` said "Migrations (17)" | Not updated after `pharmacies.0006` | Real count is now 19 (18 + the new `requests_app.0004`); fixed in both places in that file | `M7MigrationCountDocsTests` (checks every "N migrations" in the docs) |

**New migration:** `requests_app.0004_manual_testing_partial_cancel_reason_notif_request` (adds
`available_quantity`, `cancel_reason`, `Notification.request`, the `PARTIAL` choice, and fills
`cancel_reason` for existing cancelled rows). `build.sh` runs `migrate` on deploy; run
`python manage.py migrate` locally.

**Results:** ruff clean; `manage.py check` and `makemigrations --check` clean; unit tests 197/197 passed;
browser tests 70/70 passed. During the run one browser test needed a code fix (the owner's warning for a
customer-cancelled request keeps the old wording "cancelled by the customer"), and
`test_xss_search_map_popups` failed once by timing and then passed 4 times in a row with no code change.

Docs updated: `README.md`, `docs/USER_GUIDE.md`, `docs/DATABASE_ARCHITECTURE.md`, `docs/TESTING_REPORT.md`,
`docs/SYSTEM_ARCHITECTURE.md`, `docs/SECURITY_FINAL_REVIEW.md`, `docs/README.md`, `MEDIFIND_PRESENTATION.md`
(features, optional demo step, test counts) and the code line references that moved.

## Final cleanup

Branch `fix/manual-testing`, 2026-11-26. Docs, scripts and report material only; no app logic, models
or migrations changed.

- **Docs merged (9 → 4 + index):** `docs/ARCHITECTURE.md` (system, database with ER diagram, roles and
  permissions, security), `docs/DEPLOYMENT.md` (environment variables, Render, backups), `docs/TESTING.md`,
  `docs/USER_GUIDE.md`, and a short `docs/README.md` index. Removed `SYSTEM_ARCHITECTURE.md`,
  `DATABASE_ARCHITECTURE.md`, `ROLE_PERMISSION_MATRIX.md`, `SECURITY_FINAL_REVIEW.md`,
  `ENVIRONMENT_VARIABLES_GUIDE.md`, `PRODUCTION_DEPLOYMENT_GUIDE.md` and `TESTING_REPORT.md`. Older
  entries in this log still name those files; they are history.
- **Presentation:** removed the two outdated history sections; numbers checked (197 unit tests, 70
  browser tests, 7 models, 19 migrations); links point to the new docs and to `scripts/reset_demo.sh`.
- **Removed `Procfile`** (`render.yaml` has the same start command).
- **New scripts:** `scripts/reset_demo.sh` (backs up `db.sqlite3` to `../medifind_db_backup_<time>.sqlite3`,
  then `migrate` + `seed_data`), `scripts/take_screenshots.py` (temporary database, 11 screenshots at
  1366x768 in `docs/screenshots/`), `scripts/check_doc_links.py` (checks every relative Markdown link and
  anchor).
- **Diagrams** in `docs/diagrams/` as `.mmd` and PNG (rendered with `@mermaid-js/mermaid-cli` 11.4.2):
  use case, architecture, ER, request sequence, approval flow.
- **Report draft:** `docs/REPORT_DRAFT.md`, with `[TODO]` markers for the student's own details.
- **Real map tiles:** the screenshot run loaded tiles from the public OpenStreetMap server, which confirms
  the M1 fix in a real browser.
- **Checks:** link checker, ruff, `manage.py check` and the unit tests (results in the commit message and
  the summary). The browser suite was not re-run, because no app logic changed.

## Improvements from implementation.txt

Branch `feat/improvements` (from `main`, 2026-12-04). All items of `implementation.txt` except 11, 17,
19, 23 and 24 (future work). Built for speed by the student's choice: features first, then tests, then
the full suites once at the end.

| # | Item | Done |
|---|---|---|
| 1–4 | Local demo data | 7 `[DEMO]` shops in Bapatla, Chirala, Karlapalem and Ponnur on real OpenStreetMap streets (way ids in `seed_data.py`); owners named after shops (`clocktower_owner` … `patelnagar_owner` pending); Telugu names, local numbers, ORS, Calpol 650, Pantocid 40 |
| 2 | Map and distance | Maps open on Bapatla; distances 1, 2, 5, 10, 25 km (`settings.MAP_DEFAULT_CENTER`, `DISTANCE_CHOICES_KM`) |
| 5 | Price | `Inventory.price` (MRP), entered by the owner, shown to customers |
| 6 | Phone layout | Tables become cards below 576px (`table-cards` + `data-label`), folding filters, 44px touch targets, "Use my location" kept visible on phones |
| 7, 9 | Install / weak internet | Manifest + icons, `/sw.js` service worker: static files cache-first, HTML never cached, `/offline/` fallback; Chart.js only on dashboards |
| 8 | Online link | `render.yaml` (Singapore), `DEMO_SEED` + `DEMO_ADMIN_PASSWORD`; `seed_data` refuses DEBUG=False otherwise |
| 10 | Bigger text | A+ button, saved in localStorage |
| 12–16, 18 | Customers | Directions (Google Maps link), WhatsApp, other brands (same generic + strength), opening hours + Open now, back-in-stock alert (`StockAlert`, sent from `Inventory.save()`), suggestions + "Did you mean" |
| 20–22 | Owners | −1 / +1 / Out of stock buttons, "searched but not found" (`SearchLog`, no user stored), CSV upload (1 MB, 1000 rows, all-or-nothing) |
| 25–27 | Admin | Statistics, 3-tick licence checklist before approval, CSV exports (no passwords, formula-safe) |
| 28–32 | Safety and law | "Prescription needed" badge (H/H1, availability only, no promotion), Schedule X refused and hidden, licence on the shop page (reverses N26 by the student's decision; still not searchable), privacy page + customer account deletion, "does not sell medicines" note |
| 33–37 | Material | DFD 0/1, deployment and Gantt `.mmd`; comparison table; `docs/USER_TEST.md`; phone screenshots 13–18 + backup video; test-case table T12–T27 |

**New migrations (19 → 23):** `medicines.0004_improvements` (schedule, SearchLog),
`inventory.0004_improvements` (price), `pharmacies.0007_improvements` (opens_at, closes_at),
`requests_app.0005_improvements` (StockAlert).

**Tests:** new `tests/test_improvements_customer.py` (25), `test_improvements_owner_admin.py` (22),
`test_improvements_shell.py` (20), `e2e/test_improvements.py` (6). Existing tests changed: approve POSTs
send the three checks; seed names; the request-id check in `test_customer_dashboard` now matches
`#<id></code>` (a bare `#1` matched the new theme colour `#102A43`); the admin dashboard query budget is
11 (item 25 adds statistics queries).

**Results:** ruff, `manage.py check`, `makemigrations --check` and the link check clean. First full
run: 2 unit failures (the two test changes above) and 2 browser failures (a stale `lat=17.4156` regex
in `test_search_geolocation_allowed`, and `test_admin_revoke_cancels_requests_and_notifies` once by
timing). After the fixes: unit 264/264, browser 76/76.

**Still open:** diagram PNGs need re-rendering with mermaid-cli (sources updated); Gantt dates and user
test results are `[TODO]` for the student; alerts are in-app only; Render free plan limits.

## Final cleanup (deployed)

2026-12-04, `main`, tag v2.1. Live at https://medifind-tzh7.onrender.com (Render free web service +
Neon free PostgreSQL over SSL). No app logic, models or migrations changed; `db.sqlite3` untouched.

- **Removed:** `MediFind Test and Demo Guide.pdf` (old cities and logins) and its `:Zone.Identifier`;
  `implementation.txt` (moved to `docs/IMPROVEMENTS.md`: 31 built, 1 partly, 5 future work); old
  failure screenshots and `server.log` in `e2e/screenshots/` (ignored test output).
- **Regenerated:** screenshots (14 of 18 changed; 01, 04, 11 and 13 came out identical) and the backup
  video with the current demo data (22 shops; the old ones showed 7 shops).
- **Docs:** live link in README, DEPLOYMENT, presentation, report, user guide, architecture, user test
  and docs index; login tables split into local and online (admin password private, all other demo
  logins `password123` online, checked on the live site); the Render-database migration notes, the
  "PNG pending / render first" notes (all 9 PNGs are current) and the "Render shell" step (free plan has
  none) are gone; the presentation explains that an online approval is not reset by a redeploy (use
  Maya Bazar as the fallback pending shop).
- **Config:** `render.yaml` `ALLOWED_HOSTS` / `CSRF_TRUSTED_ORIGINS` set to the real host, so a
  Blueprint sync cannot reset them to the placeholder.
- **Numbers (checked):** 273 unit tests (21 files), 76 browser tests (8 files), 23 migrations, 9 models,
  52 app URLs, 22 shops (20 approved, 2 pending) in 10 towns, 81 medicines, 613 stock rows, 10 requests,
  30 example searches, 26 demo users.
- **Results:** ruff, `check`, `makemigrations --check`, doc links clean; unit 273/273; browser 76/76
  (one CDN download failure on the first run, passed on re-run).
- **Left as is:** unit/e2e test fixtures still use made-up Hyderabad/Bengaluru addresses (test data
  only, not demo data); `db.sqlite3.bak` (local, git-ignored backup) kept.

## v3 features (branch `feat/v3`, 2026-12-05)

Ten new features plus the Android APK preparation. Not merged yet; `main` is still v2.1.

- **Built:** (1) delivery badge (owner sets delivers + radius 1–50 km); (2) home-delivery request
  (address, phone, browser location checked server-side with Haversine against the radius; cash on
  delivery by the pharmacy itself; statuses Out for delivery → Delivered with conditional updates;
  prescription medicines say "show the prescription at delivery"); (3) "Open now only" filter on
  medicine search and `/pharmacies/` (overnight and 24-hour shops handled in the query); (4) "Closed
  today" switch; (5) "Report wrong stock" (one open report per customer, row and day; owner notified
  without the reporter's name; admin Stock Reports page); (6) minimum quantity per row with dashboard
  list; (7) expiry date: expired rows hidden everywhere a customer looks (search, medicine, shop, home
  count, other brands, requests, back-in-stock alerts), owner sees "expiring in 30 days"; (8) favourite
  shops; (9) Share on WhatsApp (shop and medicine pages); (10) prescription photo stored compressed in
  the database (`PrescriptionImage`, separate table), JPG/PNG up to 2 MB, re-encoded without EXIF,
  visible only to the customer and that shop's owner (404 for everyone else, admin included), never
  cached, deleted 30 days after the request is closed.
- **Android:** manifest completed for PWABuilder (id, maskable icons 192/512, screenshots, shortcuts),
  `/.well-known/assetlinks.json` from `ANDROID_PACKAGE_NAME` (`app.medifind.twa`) and
  `ANDROID_SHA256_FINGERPRINTS` (invalid values ignored; `[]` without one). Steps in
  `docs/ANDROID_APK.md`.
- **Demo data:** `fill_demo_extras` fills only empty v3 fields of `[DEMO]` shops (12 shops deliver,
  minimum and expiry dates on stock rows; Clock Tower gets one expired, two expiring, two below minimum)
  with conditional updates; deletes nothing, keeps quantities and "updated" times; run by `seed_data`
  and by `build.sh` when `DEMO_SEED=True`. A second run fills nothing.
- **Deploy safety:** all new columns have `db_default`, so the old code keeps running during the
  switch-over; 3 new migrations (26 in total), 3 new models (12 in total). Back up Neon before merging.
- **Tests:** `tests/test_v3_features.py` (46 tests) and `e2e/test_v3.py` (3 tests); two older tests
  adjusted for the new share link and note text. Results are in `docs/TESTING.md`, section 4.

## v3.0.1: "0 filled" in the Render build log, favicon (2026-12-06)

- **Report:** the Render build log showed `0 shops deliver, 0 expiry dates` (seed_data) and
  `delivery for 0 of 22 [DEMO] shops ... 0 of 613 stock rows` (fill_demo_extras).
- **Cause:** not a fill bug. The v3 columns are added as NULL (`delivers` with `db_default=False`), and
  `fill_demo_extras` fills exactly those NULL values. Replaying the live path (v2 database from
  `b0be0e7` with v2 `seed_data`, then the v3 migrations) fills 12 shops, 613 expiry dates and 235
  minimum values on the first run and prints the logged zeros on the second. The logged build was a
  repeat build: its seed_data line was already 0, so an earlier build had filled the data. The live
  site shows 12 "Home delivery" badges on `/pharmacies/`. The log only said what was filled in *this*
  run, so a correct "nothing left to fill" looked like a failure.
- **Fix:** both commands now also print what the `[DEMO]` shops have now
  (`v3 demo fields now set: 12 [DEMO] shops deliver, 613 stock rows have an expiry date ...`). The fill
  rule is unchanged ([DEMO] shops only, only NULL fields, conditional UPDATE, nothing deleted).
  `/favicon.ico` redirects (302, cached one day) to `static/images/favicon.ico` instead of a 404.
- **Known limit (unchanged):** if an owner clears a demo value back to empty, the next deploy fills it again.
- **Tests:** `tests/test_v3_upgrade_fill.py`: migrates back to the v2 schema, writes v2-style demo data,
  migrates to v3, runs the command (values filled), changes an owner value, runs it again (nothing
  changes, nothing deleted); plus the favicon redirect.

## v3.1: Android app on GitHub Releases (2026-12-06)

- The PWABuilder APK is published as `MediFind.apk` in the GitHub release `v3.1` (tag on `d4330bc`):
  https://github.com/sai99516/sushma_med/releases/download/v3.1/MediFind.apk. Only the APK is uploaded.
- The fingerprint in PWABuilder's `assetlinks.json` matches the live `/.well-known/assetlinks.json`
  (`app.medifind.twa`, `CA:1D:...:4B:8B`), so the app opens without a browser bar.
- `signing.keystore`, `signing-key-info.txt` and the `.aab` stay outside the repo (backup outside the
  repo and on Google Drive); `.gitignore` now blocks `*.keystore`, `*.jks`, `signing-key-info.txt`,
  `*.aab`, `*.apk`.
- QR codes in `docs/qr/` (APK and live site, made with `qrcode`, added to `requirements-dev.txt`); a
  "Download the Android app" section at the top of `README.md`; links added to `docs/ANDROID_APK.md`
  and a new section 8 in `MEDIFIND_PRESENTATION.md`. `scripts/check_doc_links.py`: all links OK.
