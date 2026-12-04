#!/usr/bin/env bash
# MediFind Production Build Script for Linux / PaaS (Render, Railway, VPS)
# Exit immediately if a command exits with a non-zero status
set -o errexit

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
fi

echo "==> Build completed successfully!"
