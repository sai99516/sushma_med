# MediFind

## Download the Android app

**[Download MediFind.apk (Android)](https://github.com/sai99516/sushma_med/releases/download/v3.1/MediFind.apk)**, or see the [release page](https://github.com/sai99516/sushma_med/releases/tag/v3.1).

| Android app (APK) | Live website |
|---|---|
| ![QR code: download the MediFind Android app](docs/qr/medifind_apk_download.png) | ![QR code: open the MediFind website](docs/qr/medifind_live_site.png) |
| Scan with an Android phone | Scan with any phone (iPhone too) |

- **Install:** open the file on the phone and allow "Install unknown apps" for the browser or file
  manager when asked. A Google Play Protect warning is normal for an app that is not from the Play
  Store: choose "Install anyway". Chrome must be installed.
- **iPhone:** there is no iPhone app. Open https://medifind-tzh7.onrender.com in Safari, tap
  Share → **Add to Home Screen**.
- Details: [docs/ANDROID_APK.md](docs/ANDROID_APK.md).

**Live demo: https://medifind-tzh7.onrender.com** (Render free web service + Neon free PostgreSQL;
the first page can take about a minute while the free service wakes up). Demo logins: see
[Demo logins](#demo-logins) below.

MediFind is a Django web app that helps people find medicines at nearby pharmacies.
This page describes version **v3.2** (2026-12-31).

- **Customers** search medicines by name, city, pincode or distance, see the
  **pharmacy-reported** stock level, the MRP and when it was last updated, and send an
  availability request to a pharmacy. A pharmacy answers each request once. Customers also get
  Directions (Google Maps) and WhatsApp buttons, opening hours with an "Open now" badge and an
  "Open now only" filter, other brands of the same medicine, search suggestions and a back-in-stock
  alert. **v3:** ask a shop that delivers for **home delivery** (inside its radius, cash on delivery,
  delivered by the pharmacy itself), attach a **prescription photo** (JPG or PNG, up to 8 MB; only that
  shop and the customer can see it), save **favourite shops**, **share** a shop or medicine on WhatsApp, and **report wrong stock**.
- **Pharmacy owners** register (one pharmacy per owner), wait for admin approval,
  keep their stock and prices up to date (quick +1 / −1 / Out of stock buttons, or a CSV file)
  and answer requests. **v3:** home delivery yes/no with a radius, Out for delivery / Delivered steps,
  a "Closed today" switch, a minimum stock per item and expiry dates (expired stock is never shown to
  customers; "expiring in 30 days" on the dashboard).
- **Admins** approve or revoke pharmacies (after a licence checklist, with a stored history and
  optional reason), manage (and archive) the medicine catalogue, monitor requests, see simple
  statistics and download CSV lists. **v3:** see and close customers' wrong-stock reports.

The demo data is local to Bapatla district, Andhra Pradesh: 22 made-up "[DEMO]" pharmacies (20
approved, 2 pending) in 10 towns (Bapatla, Chirala, Vetapalem, Karlapalem, Ponnur, Repalle,
Nizampatnam, Suryalanka, Pittalavanipalem, Parchur), 81 medicines and 613 stock rows. The live demo
has the same data. It works well on a phone and can be installed as an app; the Android
app (APK, release v3.1) is made from it with PWABuilder ([docs/ANDROID_APK.md](docs/ANDROID_APK.md)).

MediFind does not sell medicines. Stock shown is reported by pharmacies. It is not a reservation
and not medical advice. Home delivery, where a shop offers it, is done by the pharmacy itself.

## Requirements

- Python **3.11**
- No database server needed locally (SQLite). Production uses PostgreSQL (Neon).

## Quick start

```bash
git clone <repo-url> medifind && cd medifind
python scripts/setup.py                  # Windows: py scripts\setup.py
.venv/bin/python manage.py runserver     # Windows: .venv\Scripts\python.exe manage.py runserver
```

Open http://127.0.0.1:8000

`scripts/setup.py` checks for Python 3.11+, creates `.venv`, installs `requirements.txt`, copies
`.env.example` to `.env` (if missing), runs `migrate`, and runs `seed_data` when the database is new.
It prints the exact command to start the server.

**Fresh demo database:** `python scripts/setup.py --reset` (Windows: `py scripts\setup.py --reset`)
moves `db.sqlite3` to a timestamped backup in the parent folder, then runs `migrate` and `seed_data`
(so "[DEMO] Patel Nagar Pharmacy" is pending again for the demo).

### Manual setup (same steps by hand)

Linux / Mac:

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env               # local-safe: DEBUG=True, SQLite, console email
python manage.py migrate
python manage.py seed_data         # demo data; refuses to run when DEBUG=False
python manage.py runserver
```

Windows (cmd or PowerShell):

```bat
py -3.11 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
python manage.py migrate
python manage.py seed_data
python manage.py runserver
```

`DEBUG` defaults to **False**. Without `DEBUG=True` in `.env` the app requires a
real `SECRET_KEY` and `ALLOWED_HOSTS` and will not start.

### Demo logins

`seed_data` creates 26 demo users: 1 admin, 3 customers and 22 pharmacy owners (one per shop).

| Role | Username | Local (`seed_data`, DEBUG=True) | Online demo |
|---|---|---|---|
| Admin | `admin` | `admin123` | **private**: the `DEMO_ADMIN_PASSWORD` set in the Render dashboard; it is not in this repository |
| Customers | `customer1`, `customer2`, `customer3` | `password123` | `password123` |
| Pharmacy owner (big shop, Bapatla) | `clocktower_owner` | `password123` | `password123` |
| Pharmacy owner (big shop, Repalle) | `repalletown_owner` | `password123` | `password123` |
| Pharmacy owner (village shop, Nizampatnam) | `harbourroad_owner` | `password123` | `password123` |
| Pending pharmacy owners (for the approval demo) | `patelnagar_owner`, `mayabazar_owner` | `password123` | `password123` |

All 22 demo pharmacies have an owner login named after the shop (for example `kothapeta_owner`), all
with `password123`, locally and online. Only the admin password differs. The login page lists the demo
logins only when DEBUG=True, so the online login page does not show them.

All demo logins are listed in [docs/USER_GUIDE.md](docs/USER_GUIDE.md#7-demo-data).
Never run `seed_data` against a production database with real users: it creates logins with public passwords.

## Running the tests

```bash
python manage.py test tests            # 377 unit/integration tests (27 files)

pip install -r requirements-dev.txt    # browser tests (83 in 9 files, Playwright + Chromium) and ruff
python -m playwright install chromium
python -m pytest e2e                   # builds its own temporary database
python -m ruff check .                 # lint
```

GitHub Actions (`.github/workflows/ci.yml`) runs all of this on every push.
Details: [docs/TESTING.md](docs/TESTING.md).

## Deploying (Render + Neon)

Live at https://medifind-tzh7.onrender.com. `render.yaml` is a Render Blueprint (free web service,
Singapore region). The database is an external **Neon** PostgreSQL (free, does not expire; SSL
required), whose connection string goes into the `DATABASE_URL` variable. `build.sh` runs on every
deploy. With `DEMO_SEED=True` the build also runs `seed_data`, which creates the demo data or makes it
fresh again (dates, stock, demo shops, example requests and searches). It never changes real shops,
users or requests.
Step-by-step guide and every environment variable: [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

## Known limitations

- Stock is self-reported by pharmacies; freshness is shown as "updated X ago".
  Anything older than 24h is marked "confirm before visiting".
- Login rate limiting (5 wrong passwords per username and address, 15 minutes) uses Django's
  local-memory cache, so it is per process (not shared between several gunicorn workers or instances).
- Notifications (requests and back-in-stock alerts) are in-app only. There is no SMS and no
  email for them. Email is only for password reset, and the online demo has no email: there the reset
  page says that it is not available.
- English only; no Telugu pages yet.
- No native Android app (the APK is the website in a Trusted Web Activity), no billing-software link,
  no online ordering or payment (delivery is cash on delivery by the pharmacy), no reminders, no
  delivery tracking.
- The delivery radius is a straight line from the shop, checked against the location the customer's
  browser shares; the shop can still answer Unavailable.
- Prescription photos are stored in the database (Render's free disk does not last); 30 days after
  the request is closed nobody can open them any more, and they are deleted.
- Free Render plan: the web service sleeps after about 15 minutes without visitors (the first load
  then takes about a minute). The free Neon database has 0.5 GB of storage.
- The project has no backup script; see the manual `pg_dump` commands in [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md#4-backups).

## Documentation

Start at [docs/README.md](docs/README.md): user guide, architecture, testing, deployment, the
improvements list (built and future work), the report draft, the user-test plan, diagrams, screenshots
and a backup demo video. Demo script and likely questions:
[MEDIFIND_PRESENTATION.md](MEDIFIND_PRESENTATION.md). History of every review finding and fix:
[MEDIFIND_REVIEW.md](MEDIFIND_REVIEW.md).
