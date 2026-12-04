# Deployment and settings

How to configure MediFind with environment variables and how to put it online on Render.
For the local setup see the project [README](../README.md). Checked against the code on branch
`feat/improvements` (2026-12-04); the app has not been deployed from this code yet.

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
| `DATABASE_URL` | unset → SQLite `db.sqlite3` | PostgreSQL connection string in production |
| `SECURE_SSL_REDIRECT` | `True` | HTTP → HTTPS (only when DEBUG is False). Set `False` to test on plain `http://localhost` |
| `SECURE_HSTS_SECONDS` | `31536000` | HSTS time (only when DEBUG is False) |
| `USE_MANIFEST_STATIC` | True when `DATABASE_URL` is set and DEBUG is False | Hashed, compressed static files; needs `collectstatic` |
| `TRUSTED_PROXY_COUNT` | `0` | Reverse proxies in front of the app. Render: `1` (used for the login rate limit) |
| `LOGIN_RATE_LIMIT_ATTEMPTS` / `_IP_ATTEMPTS` / `_WINDOW` | `5` / `20` / `900` | Failed logins per IP + username, per IP, and seconds the counters last |
| `EMAIL_BACKEND` | console (prints emails in the terminal) | `django.core.mail.backends.smtp.EmailBackend` to really send |
| `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_USE_TLS`, `EMAIL_USE_SSL` | `localhost`, `587`, `True`, `False` | SMTP server (password reset only) |
| `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD` | empty | SMTP login |
| `DEFAULT_FROM_EMAIL`, `SERVER_EMAIL`, `EMAIL_TIMEOUT` | `MediFind <noreply@localhost>`, same, `10` | Sender and timeout |
| `PYTHON_VERSION` | `3.11.9` in `render.yaml` | Render only: which Python to install |
| `DEMO_SEED` | unset (`True` in `render.yaml`) | `True`: `build.sh` runs `seed_data` on every deploy, and `seed_data` may run with DEBUG=False (online demo only) |
| `DEMO_ADMIN_PASSWORD` | none (you type it in the Render dashboard) | Password of the demo `admin` user online. Needs at least 12 characters, or `seed_data` stops |

Fixed settings: `TIME_ZONE = 'Asia/Kolkata'` with `USE_TZ = True`; after login → dashboard, after
logout → home; logs go to the console.

## 2. Deploy to Render

| File | Job |
|---|---|
| `render.yaml` | Render Blueprint: one free web service `medifind` (start command `gunicorn config.wsgi:application`) and one free PostgreSQL database, both in the **Singapore** region (closest to India), with the variables above |
| `build.sh` | Runs on every deploy: `pip install -r requirements.txt`, `collectstatic`, `migrate` (23 migrations), and `seed_data` when `DEMO_SEED=True` |
| `.github/workflows/ci.yml` | GitHub Actions: lint, checks and both test suites on every push |

### Step by step (online demo with the demo data)

1. **Push the code to GitHub.** Commit your work and push the branch you want online (for example
   `main`) to your GitHub repository.
2. **Make a Render account** at https://render.com (sign up with GitHub; the free plan is enough).
   Allow Render to read your repository.
3. **Create the Blueprint.** In the Render dashboard click **New > Blueprint**, choose your repository
   and the branch. Render reads `render.yaml` and shows one web service (`medifind`) and one database
   (`medifind-postgres`).
4. **Set `DEMO_ADMIN_PASSWORD`.** Render asks for it because it has `sync: false`. Type a strong
   password with **at least 12 characters**. This is the password of the `admin` user online (not
   `admin123`). Without it, or if it is shorter, `seed_data` stops and the deploy fails.
5. **Email variables are optional.** Render also asks for `EMAIL_HOST`, `EMAIL_HOST_USER`,
   `EMAIL_HOST_PASSWORD` and `DEFAULT_FROM_EMAIL`. You can leave them empty; then only the password
   reset emails do not work.
6. Click **Apply** (or **Create**) and **wait for the build**. It takes a few minutes. The log shows
   `build.sh`: install, collect static files, migrate, "Adding demo data", "Build completed
   successfully!".
7. **Fix the address.** Open the `medifind` service and copy its real address, for example
   `https://medifind-ab12.onrender.com`. Under **Environment** set:
   - `ALLOWED_HOSTS` = `medifind-ab12.onrender.com` (no `https://`, no `/`)
   - `CSRF_TRUSTED_ORIGINS` = `https://medifind-ab12.onrender.com`

   Save. Render deploys again. A wrong host gives "400 Bad Request"; a wrong origin makes every form
   (login too) fail with "403 CSRF verification failed". (If your service really got the name
   `medifind.onrender.com`, the values in `render.yaml` are already right.)
8. **Open the link** and log in: `admin` with your `DEMO_ADMIN_PASSWORD`, `clocktower_owner` or
   `customer1` with `password123` (all demo logins: [USER_GUIDE.md](USER_GUIDE.md#7-demo-data)).
   The login page does not list the demo logins online (DEBUG is False), so write them on your slides.

`render.yaml` already sets `DEBUG=False`, a generated `SECRET_KEY`, `DATABASE_URL`, HTTPS settings,
`TRUSTED_PROXY_COUNT=1`, `DEMO_SEED=True` and `PYTHON_VERSION`.

### Things to know about the free plan and the demo data

- **The free web service sleeps** after about 15 minutes with no visitors. The next visit wakes it, and
  that first page takes about a minute. **Open the link a few minutes before your demo.**
- **The free PostgreSQL database expires after 30 days.** Deploy close to your submission date, or move
  to a paid database plan. After it expires the data is gone and you must create a new one.
- **The demo passwords are public.** Every demo customer and owner has the password `password123`, and
  it is written in this repository. Anyone with the link can log in to those accounts. This is fine for
  a demo, but **never put real data** (real people, real phone numbers, real stock) in this deployment.
- **`seed_data` runs on every deploy** while `DEMO_SEED=True`. It does not create duplicates
  (`get_or_create`), but it **resets** the demo passwords (and the admin password to
  `DEMO_ADMIN_PASSWORD`) and puts the stock quantities of the seeded rows back to the demo numbers.
  Your own new pharmacies, medicines and requests stay. If you do not want this, set `DEMO_SEED` to
  `False` in the dashboard after the first deploy.

### Without demo data (a real deployment)

Set `DEMO_SEED=False` (or delete it) before the first deploy. Then create the first admin with
`python manage.py createsuperuser` in a Render shell and add pharmacies and medicines through the app.
`seed_data` refuses to run when DEBUG is False unless `DEMO_SEED=True` and a strong
`DEMO_ADMIN_PASSWORD` are set.

`TRUSTED_PROXY_COUNT=1` matters: without it every visitor seems to come from Render's proxy, and the
login rate limit would block everyone after 5 failed logins.

## 3. Test production settings locally

```bash
export DEBUG=False SECRET_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(55))')"
export ALLOWED_HOSTS=localhost,127.0.0.1 SECURE_SSL_REDIRECT=False USE_MANIFEST_STATIC=True
python manage.py collectstatic --no-input
python manage.py check --deploy      # warns about the SSL redirect, which is off here on purpose
gunicorn config.wsgi:application
```

## 4. Backups

There is no backup script. Manual options:

```bash
pg_dump "$DATABASE_URL" -F c -f medifind_$(date +%Y%m%d).dump                     # PostgreSQL
pg_restore -d "$DATABASE_URL" --clean --no-owner medifind_YYYYMMDD.dump
python manage.py dumpdata --natural-foreign --natural-primary -e contenttypes -e auth.Permission --indent 2 > backup.json
```

Locally, copy `db.sqlite3` while the server is stopped, or use `python scripts/setup.py --reset` (it keeps a
backup).

## 5. Known limits

- The login rate limit uses an in-memory cache, so several Gunicorn workers each count separately.
- Free Render plan: the service sleeps after about 15 minutes idle, and the free database expires after
  30 days (see section 2).
- The service worker (offline page) works only over HTTPS or on `localhost`. Render gives HTTPS.
- `static/admin/js/admin/RelatedObjectLookups.js` patches a Django admin file; delete it after
  upgrading to Django 6.x.
