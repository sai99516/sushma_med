# Deployment and settings

How to configure MediFind with environment variables and how to put it online for free: the web app on
**Render** (free web service) and the database on **Neon** (free PostgreSQL, does not expire).
For the local setup see the project [README](../README.md).

**Live demo: https://medifind-tzh7.onrender.com**, deployed from `main` with the
steps in section 2 (v3.2 goes online when `final/v3.2` is merged into `main`): Render free web service `medifind` (Singapore) and a Neon free PostgreSQL project
(AWS Singapore), connected over SSL.

## 1. Environment variables

`config/settings.py` reads a `.env` file in the project folder (`load_dotenv()`); real environment
variables win over `.env`. Yes/no values accept `true`, `1`, `yes` or `on`.

- `.env.example`: safe for local use (DEBUG=True, SQLite, console email). Copy it to `.env`.
- `.env.production.example`: every production variable with placeholders. Set them on the host;
  never commit real values.

| Variable | Default | Meaning |
|---|---|---|
| `DEBUG` | `False` | Developer mode: detailed errors, demo logins shown, `seed_data` allowed. Never on in production |
| `SECRET_KEY` | none | Signs sessions and tokens. **Required when DEBUG is False**. Generate: `python -c "import secrets; print(secrets.token_urlsafe(55))"` |
| `ALLOWED_HOSTS` | `localhost,127.0.0.1,[::1]` with DEBUG, else empty | Host names the app answers to (comma-separated, no `*`) |
| `CSRF_TRUSTED_ORIGINS` | empty | Origins with scheme, for example `https://your-app.onrender.com` |
| `DATABASE_URL` | unset → SQLite `db.sqlite3` | PostgreSQL connection string in production (the Neon connection string, section 2) |
| `DATABASE_SSLMODE` | `require` when DEBUG is False, else none | SSL mode for PostgreSQL. Added to the connection unless `DATABASE_URL` already has `?sslmode=...` (the URL wins). Neon needs `require` (or stricter); use `disable` only for a local PostgreSQL without SSL |
| `SECURE_SSL_REDIRECT` | `True` | HTTP → HTTPS (only when DEBUG is False). Set `False` to test on plain `http://localhost` |
| `SECURE_HSTS_SECONDS` | `31536000` | HSTS time (only when DEBUG is False) |
| `USE_MANIFEST_STATIC` | True when `DATABASE_URL` is set and DEBUG is False | Hashed, compressed static files; needs `collectstatic` |
| `TRUSTED_PROXY_COUNT` | `0` | Reverse proxies in front of the app. Render: `1` (used for the login rate limit) |
| `LOGIN_RATE_LIMIT_ATTEMPTS` / `_IP_ATTEMPTS` / `_WINDOW` | `5` / `0` (= off) when `TRUSTED_PROXY_COUNT` is above 0, else `20` / `900` | Failed logins per username + address, per address with any username, and seconds the counters last. Do not set `_IP_ATTEMPTS` on Render: many visitors may share one address there, and then one person could block the login for everybody |
| `EMAIL_BACKEND` | console (prints emails in the terminal) | `django.core.mail.backends.smtp.EmailBackend` to really send |
| `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_USE_TLS`, `EMAIL_USE_SSL` | empty, `587`, `True`, `False` | SMTP server (password reset only). Without `EMAIL_HOST` (or with the console backend when DEBUG is False) the reset page says that password reset by email is not available |
| `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD` | empty | SMTP login |
| `DEFAULT_FROM_EMAIL`, `SERVER_EMAIL`, `EMAIL_TIMEOUT` | `MediFind <noreply@localhost>`, same, `10` | Sender and timeout |
| `CONTACT_EMAIL` | empty (`sync: false` in `render.yaml`) | Contact address on the privacy page. Empty: the page has no "Contact" part |
| `PYTHON_VERSION` | `3.11.9` in `render.yaml` | Render only: which Python to install |
| `DEMO_SEED` | unset (`True` in `render.yaml`) | `True`: `build.sh` runs `seed_data` on every deploy, and `seed_data` may run with DEBUG=False (online demo only) |
| `DEMO_ADMIN_PASSWORD` | none (you type it in the Render dashboard) | Password of the demo `admin` user online. Needs at least 12 characters, or `seed_data` stops |
| `ANDROID_PACKAGE_NAME` | `app.medifind.twa` (also in `render.yaml`) | v3: package name of the Android app, listed in `/.well-known/assetlinks.json` ([ANDROID_APK.md](ANDROID_APK.md)) |
| `ANDROID_SHA256_FINGERPRINTS` | empty (`sync: false` in `render.yaml`) | v3: SHA-256 fingerprint(s) of the APK signing key, comma-separated (`AB:CD:...`, 32 pairs). Empty: `assetlinks.json` is `[]` and the app shows a browser bar |

Fixed settings: `TIME_ZONE = 'Asia/Kolkata'` with `USE_TZ = True`; after login → dashboard, after
logout → home; logs go to the console.

## 2. Deploy to Render (web app) + Neon (database)

The database is an external **Neon** PostgreSQL on Neon's free plan, which does not expire. Render only
runs the web service and connects to Neon over SSL.

| File | Job |
|---|---|
| `render.yaml` | Render Blueprint: one free web service `medifind` (start command `gunicorn config.wsgi:application`) in the **Singapore** region (closest to India), with the variables above. No database: `DATABASE_URL` has `sync: false`, so Render asks you for the Neon connection string |
| `build.sh` | Runs on every deploy: stops with an error if `DATABASE_URL` is missing on Render, then `pip install -r requirements.txt`, `collectstatic`, `migrate` (27 migrations, creates the tables in Neon), and, when `DEMO_SEED=True`, `seed_data` (creates or refreshes the demo data). If `seed_data` fails, the build stops with a clear error and no demo data is changed |
| `config/settings.py` | Reads `DATABASE_URL` and makes PostgreSQL connections use `sslmode=require` when DEBUG is False |
| `.github/workflows/ci.yml` | GitHub Actions: lint, checks and both test suites on every push |

### Step by step (online demo with the demo data)

**Part A: create the database on Neon**

1. **Make a Neon account** at https://neon.tech (sign up with GitHub or Google; the **Free** plan is
   enough, no credit card).
2. **Create a project.** Neon asks for a project name, a PostgreSQL version and a region.
   - Name: `medifind`
   - PostgreSQL version: the default (newest) is fine
   - Region: **AWS Asia Pacific (Singapore)**, the same area as the Render service, so every
     database query is fast

   Click **Create project**. Neon creates a database called `neondb` with an owner role (for example
   `neondb_owner`).
3. **Copy the connection string.** On the project dashboard click **Connect**. In the dialog:
   - Branch `main`, database `neondb`, role `neondb_owner` (the defaults)
   - Turn **Connection pooling off** (use the *direct* connection; the host name must **not**
     contain `-pooler`). See the note below.
   - Copy the string. It looks like this (one line):

     ```
     postgresql://neondb_owner:AbC123xyz@ep-cool-name-a1b2c3d4.ap-southeast-1.aws.neon.tech/neondb?sslmode=require&channel_binding=require
     ```

   Keep it secret: it contains the database password. Never commit it to Git. It must end with
   `?sslmode=require` (Neon adds it, together with `&channel_binding=require`); if it does not, add
   `?sslmode=require` yourself. MediFind also adds `sslmode=require` on its own when DEBUG is False,
   so the connection is always encrypted.

   *Why the direct connection:* the pooled host (`-pooler`) goes through PgBouncer in transaction
   mode, which does not work with Django's persistent connections and server-side cursors without
   extra settings. The free Render service runs one small Gunicorn process, so the direct connection
   (up to about 100 connections on the free plan) is more than enough.

**Part B: create the web service on Render**

4. **Push the code to GitHub.** Commit your work and push the branch you want online (for example
   `main`) to your GitHub repository.
5. **Make a Render account** at https://render.com (sign up with GitHub; the free plan is enough).
   Allow Render to read your repository.
6. **Create the Blueprint.** In the Render dashboard click **New > Blueprint**, choose your repository
   and the branch. Render reads `render.yaml` and shows **one web service** (`medifind`) and no
   database.
7. **Fill in the values Render asks for** (the variables with `sync: false`):
   - `DATABASE_URL`: paste the **Neon connection string** from step 3, exactly as copied (no quotes,
     no spaces).
   - `DEMO_ADMIN_PASSWORD`: a strong password with **at least 12 characters**. This is the password
     of the `admin` user online (not `admin123`). Without it, or if it is shorter, `seed_data` stops
     and the deploy fails.
   - `CONTACT_EMAIL`: optional, the contact address on the privacy page.
   - `ANDROID_SHA256_FINGERPRINTS`: optional, only for the Android app ([ANDROID_APK.md](ANDROID_APK.md)).

   There are no `EMAIL_*` values: Render's free plan
   [blocks the SMTP ports](https://render.com/docs/outbound-connections) (25, 465, 587), so the online
   reset page says that password reset is not available. If an older service still has `EMAIL_*` values,
   delete them; with an `EMAIL_HOST` the page would show the form again, but no email would arrive.
8. Click **Apply** (or **Create**) and **wait for the build**. It takes a few minutes. The log shows
   `build.sh`: install, collect static files, migrate ("Applying ... OK" lines: the tables are now in
   Neon), "Adding or refreshing demo data", "Build completed successfully!".
9. **Check the address.** Open the `medifind` service and copy its real address. The live demo got
   `https://medifind-tzh7.onrender.com`, and `render.yaml` already has these values:
   - `ALLOWED_HOSTS` = `medifind-tzh7.onrender.com` (no `https://`, no `/`)
   - `CSRF_TRUSTED_ORIGINS` = `https://medifind-tzh7.onrender.com`

   If your service got another name, set both under **Environment** (and in `render.yaml`) and save;
   Render deploys again. A wrong host gives "400 Bad Request"; a wrong origin makes every form (login
   too) fail with "403 CSRF verification failed".
10. **Open the link** and log in. Online, the demo passwords are:
    - `admin`: your `DEMO_ADMIN_PASSWORD` (private; never write it in the repository or on slides);
    - all customers (`customer1`–`customer3`) and all 22 owners (for example `clocktower_owner`,
      `patelnagar_owner`): `password123`, the same as locally.

    All demo logins: [USER_GUIDE.md](USER_GUIDE.md#7-demo-data). The login page does not list them
    online (DEBUG is False), so write the non-admin ones on your slides.
11. **Check the data is in Neon (optional).** In the Neon dashboard open **Tables** (or the **SQL
    Editor** and run `SELECT count(*) FROM pharmacies_pharmacy;`). You should see the demo pharmacies.

`render.yaml` already sets `DEBUG=False`, a generated `SECRET_KEY`, `DATABASE_SSLMODE=require`, HTTPS
settings, `TRUSTED_PROXY_COUNT=1`, `DEMO_SEED=True` and `PYTHON_VERSION`.

### Troubleshooting the database connection

| Build log shows | Cause and fix |
|---|---|
| `ERROR: DATABASE_URL is not set` | The variable is empty. Service > **Environment** > set `DATABASE_URL` to the Neon string, save |
| `password authentication failed for user ...` | The string was copied wrong or the password was reset in Neon. Copy it again from **Connect** |
| `SSL connection is required` / `connection is insecure` | `sslmode` is missing or `disable`. The URL should end with `?sslmode=require`, and `DATABASE_SSLMODE` must not be `disable` |
| `could not translate host name` | Spaces, quotes or a cut-off host in `DATABASE_URL`. Paste the whole string again |
| `Unknown scheme` (dj-database-url) | The string must start with `postgresql://` or `postgres://` |

### Things to know about the free plan and the demo data

- **The free web service sleeps** after about 15 minutes with no visitors. The next visit wakes it, and
  that first page takes about a minute. **Open the link a few minutes before your demo.**
- **The Neon free database does not expire**, but it has limits: 0.5 GB of storage (MediFind's demo
  data needs only a few MB) and the database **sleeps after about 5 minutes** with no queries. The first
  query after that waits a moment (well under a second) while Neon starts it again; you will not
  notice it next to the Render wake-up time.
- **Do not delete the Neon project.** Deleting it deletes the data. Changing the Neon password (role
  **Reset password**) means you must paste the new connection string into Render's `DATABASE_URL`.
- **The demo passwords are public.** Every demo customer and owner has the password `password123`, and
  it is written in this repository. Anyone with the link can log in to those accounts. This is fine for
  a demo, but **never put real data** (real people, real phone numbers, real stock) in this deployment.
- **`seed_data` runs on every deploy** while `DEMO_SEED=True` and makes the demo data fresh again, in one
  transaction (if a step fails, nothing is changed and the build stops):
  - the 22 demo shops get back their name, address, hours and approval state, so **"[DEMO] Patel Nagar
    Pharmacy" and "[DEMO] Maya Bazar Pharmacy" are pending again**;
  - the demo stock gets back its quantities, prices, "updated" times, delivery, minimum and expiry dates;
  - the 10 example requests and the 30 example searches get recent dates;
  - the demo accounts get back their details and passwords (`admin`: `DEMO_ADMIN_PASSWORD`).

  Changes that visitors made to demo shops and demo accounts are lost. Everything else stays as it is: real
  shops, users, requests, photos, searches and notifications. A demo shop is recognised by its registration
  number **and** its owner account, not by its name. If a demo username or number belongs to somebody else,
  the refresh stops with an explanation. To switch it off, set `DEMO_SEED` to `False` in the dashboard.
- **Deploy again on the day of a demo** (Render: **Manual Deploy**). 24 hours after a deploy the demo stock
  starts to show "confirm before visiting", because nobody updates it.
- `python manage.py fill_demo_extras` (with `--dry-run` to only look) still exists for older databases: it
  fills only empty delivery, minimum and expiry fields of the demo shops. `build.sh` does not need it any more.
- **Prescription photos are stored in Neon** (Render's free disk is wiped on every deploy). Each photo is
  usually 100–600 KB after compression, so the 0.5 GB limit allows roughly a thousand. 30 days after its
  request is closed a photo gives 404 at once; it is deleted the next time somebody sends a request or
  opens the home page or a dashboard (at most one clean-up per 6 hours from these pages).

### Without demo data (a real deployment)

Set `DEMO_SEED=False` (or delete it) before the first deploy. Then create the first admin and add
pharmacies and medicines through the app. The free Render plan has no shell, so run `createsuperuser`
on your own computer against the Neon database (the project venv, the Neon string in quotes):

```bash
DEBUG=False SECRET_KEY=any-local-value ALLOWED_HOSTS=localhost \
  DATABASE_URL="NEON_CONNECTION_STRING" python manage.py createsuperuser
```

`seed_data` refuses to run when DEBUG is False unless `DEMO_SEED=True` and a strong
`DEMO_ADMIN_PASSWORD` are set.

`TRUSTED_PROXY_COUNT=1` matters: without it every visitor seems to come from Render's proxy, and the
limit of 20 failed logins per address would then block the login for everybody.

## 3. Test production settings locally

```bash
export DEBUG=False SECRET_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(55))')"
export ALLOWED_HOSTS=localhost,127.0.0.1 SECURE_SSL_REDIRECT=False USE_MANIFEST_STATIC=True
python manage.py collectstatic --no-input
python manage.py check --deploy      # warns about the SSL redirect, which is off here on purpose
gunicorn config.wsgi:application
```

## 4. Backups

**Before merging a new version into `main`** (which deploys and runs new migrations on Neon; v3.2 adds
`medicines` 0005), take a backup:
in the Neon dashboard create a **branch** of the main branch (an instant copy you can switch back to),
or run the `pg_dump` command below.

There is no backup script. Neon keeps a short restore window on the free plan (you can restore a branch to
an earlier point in time in the Neon dashboard), but take your own copy before a demo. Manual options:

```bash
pg_dump "$DATABASE_URL" -F c -f medifind_$(date +%Y%m%d).dump                     # PostgreSQL
pg_restore -d "$DATABASE_URL" --clean --no-owner medifind_YYYYMMDD.dump
python manage.py dumpdata --natural-foreign --natural-primary -e contenttypes -e auth.Permission --indent 2 > backup.json
```

Locally, copy `db.sqlite3` while the server is stopped, or use `python scripts/setup.py --reset` (it keeps a
backup).

## 5. Known limits

- The login rate limit uses an in-memory cache, so several Gunicorn workers each count separately. It counts
  per username and address, so somebody can still try a few passwords on many usernames.
- No password reset by email on Render's free plan (SMTP ports are blocked). An admin can set a new password
  in Django admin.
- Free Render plan: the service sleeps after about 15 minutes idle. The free Neon database does not
  expire, but has 0.5 GB of storage and sleeps after about 5 minutes idle (see section 2).
- The service worker (offline page) works only over HTTPS or on `localhost`. Render gives HTTPS.
- Uploads: Django checks the 8 MB photo limit after the file has arrived; there is no upload limit in
  front of the app on the free plan.
- `static/admin/js/admin/RelatedObjectLookups.js` patches a Django admin file; delete it after
  upgrading to Django 6.x.
