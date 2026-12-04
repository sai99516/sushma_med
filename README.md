# MediFind

MediFind is a Django web app that helps people find medicines at nearby pharmacies.

- **Customers** search medicines by name, city, pincode or distance, see the
  **pharmacy-reported** stock level, the MRP and when it was last updated, and send an
  availability request to a pharmacy. A pharmacy answers each request once. Customers also get
  Directions (Google Maps) and WhatsApp buttons, opening hours with an "Open now" badge, other
  brands of the same medicine, search suggestions and a back-in-stock alert.
- **Pharmacy owners** register (one pharmacy per owner), wait for admin approval,
  keep their stock and prices up to date (quick +1 / −1 / Out of stock buttons, or a CSV file)
  and answer requests.
- **Admins** approve or revoke pharmacies (after a licence checklist, with a stored history and
  optional reason), manage (and archive) the medicine catalogue, monitor requests, see simple
  statistics and download CSV lists.

The demo data is local: 22 made-up "[DEMO]" pharmacies and 81 medicines across Bapatla district
(Bapatla, Chirala, Vetapalem, Karlapalem, Ponnur, Repalle, Nizampatnam, Suryalanka, Pittalavanipalem,
Parchur; Andhra Pradesh). It works well on a phone and can be installed as an app.

MediFind does not sell medicines. Stock shown is reported by pharmacies. It is not a reservation
and not medical advice.

## Requirements

- Python **3.11**
- No database server needed locally (SQLite). Production uses PostgreSQL.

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

### Demo logins (only after `seed_data`, only shown when DEBUG=True)

| Role | Username | Password |
|---|---|---|
| Admin | `admin` | `admin123` |
| Pharmacy owner (big shop, Bapatla) | `clocktower_owner` | `password123` |
| Pharmacy owner (big shop, Repalle) | `repalletown_owner` | `password123` |
| Pharmacy owner (village shop, Nizampatnam) | `harbourroad_owner` | `password123` |
| Pending pharmacy owners (for the approval demo) | `patelnagar_owner`, `mayabazar_owner` | `password123` |
| Customers | `customer1`, `customer2`, `customer3` | `password123` |

All 22 demo pharmacies have an owner login named after the shop (for example `kothapeta_owner`), all
with `password123`.

The online demo on Render uses the same logins, except the admin password, which is set by
`DEMO_ADMIN_PASSWORD` (see [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)).

All demo logins are listed in [docs/USER_GUIDE.md](docs/USER_GUIDE.md#7-demo-data).
Never run `seed_data` against a production database.

## Running the tests

```bash
python manage.py test tests            # 273 unit/integration tests

pip install -r requirements-dev.txt    # browser tests (76, Playwright + Chromium) and ruff
python -m playwright install chromium
python -m pytest e2e                   # builds its own temporary database
python -m ruff check .                 # lint
```

GitHub Actions (`.github/workflows/ci.yml`) runs all of this on every push.
Details: [docs/TESTING.md](docs/TESTING.md).

## Deploying to Render

`render.yaml` is a Render Blueprint (free web service, Singapore region). The database is an external
**Neon** PostgreSQL (free, does not expire; SSL required), whose connection string goes into the
`DATABASE_URL` variable. `build.sh` runs on every deploy. With `DEMO_SEED=True` the build also adds the demo data.
Step-by-step guide and every environment variable: [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

## Known limitations

- Stock is self-reported by pharmacies; freshness is shown as "updated X ago".
  Anything older than 24h is marked "confirm before visiting".
- Login rate limiting uses Django's local-memory cache, so it is per process
  (not shared between several gunicorn workers or instances).
- Notifications (requests and back-in-stock alerts) are in-app only. There is no SMS and no
  email for them (email is only for password reset).
- English only; no Telugu pages yet.
- No native Android app, no billing-software link, no ordering, reminders or prescription upload.
- Free Render plan: the web service sleeps after about 15 minutes without visitors (the first load
  then takes about a minute). The free Neon database has 0.5 GB of storage.
- The project has no backup script; check what your Render database plan offers.

## Documentation

Start at [docs/README.md](docs/README.md): user guide, architecture, testing, deployment, the report
draft, the user-test plan, diagrams, screenshots and a backup demo video. Demo script and likely questions:
[MEDIFIND_PRESENTATION.md](MEDIFIND_PRESENTATION.md). History of every review finding and fix:
[MEDIFIND_REVIEW.md](MEDIFIND_REVIEW.md).
