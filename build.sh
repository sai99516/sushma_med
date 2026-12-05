#!/usr/bin/env bash
# MediFind Production Build Script for Linux / PaaS (Render, Railway, VPS)
# Exit immediately if a command exits with a non-zero status
set -o errexit

# On Render (which sets RENDER=true) the database is an external Neon PostgreSQL.
# Without DATABASE_URL Django would fall back to a throwaway SQLite file, so stop here.
if [ "${RENDER:-}" = "true" ] && [ -z "${DATABASE_URL:-}" ]; then
  echo "ERROR: DATABASE_URL is not set. Paste your Neon connection string into the" >&2
  echo "       DATABASE_URL environment variable of the Render service (docs/DEPLOYMENT.md)." >&2
  exit 1
fi

echo "==> Installing Python dependencies..."
pip install -r requirements.txt

echo "==> Collecting static assets (with WhiteNoise compression)..."
python manage.py collectstatic --no-input

echo "==> Applying database migrations..."
python manage.py migrate --no-input

# Item 8: online demo only. Set DEMO_SEED=True and DEMO_ADMIN_PASSWORD in the Render dashboard.
if [ "${DEMO_SEED:-}" = "True" ]; then
  echo "==> Adding demo data (seed_data, DEMO_SEED=True)..."
  python manage.py seed_data
  # v3: fills only the NEW demo fields (delivery, minimum stock, expiry) of [DEMO] shops where
  # they are still empty. Deletes nothing; safe on every deploy.
  echo "==> Filling v3 demo fields (fill_demo_extras)..."
  python manage.py fill_demo_extras
fi

echo "==> Build completed successfully!"
