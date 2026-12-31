import os
from pathlib import Path
import dj_database_url
from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

# Load local environment variables from .env file if present
load_dotenv()

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent

# Quick-start development settings - unsuitable for production
# See https://docs.djangoproject.com/en/5.2/howto/deployment/checklist/

def env_bool(name, default=False):
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in ('true', '1', 'yes', 'on')


# DEBUG is off unless explicitly turned on (e.g. DEBUG=True in a local .env).
DEBUG = env_bool('DEBUG', False)

# SECRET_KEY must come from the environment in production. A fixed,
# clearly insecure key is only allowed for local development (DEBUG=True).
SECRET_KEY = os.environ.get('SECRET_KEY', '').strip()
if not SECRET_KEY:
    if DEBUG:
        SECRET_KEY = 'django-insecure-local-development-only-do-not-use-in-production'
    else:
        raise ImproperlyConfigured(
            'SECRET_KEY environment variable is not set. Set SECRET_KEY (and DEBUG=False) '
            'in production, or set DEBUG=True in a local .env file for development.'
        )

# No wildcard default. Locally (DEBUG=True) only loopback hosts are allowed.
_default_hosts = 'localhost,127.0.0.1,[::1]' if DEBUG else ''
ALLOWED_HOSTS = [h.strip() for h in os.environ.get('ALLOWED_HOSTS', _default_hosts).split(',') if h.strip()]

CSRF_TRUSTED_ORIGINS = [
    origin.strip()
    for origin in os.environ.get('CSRF_TRUSTED_ORIGINS', '').split(',')
    if origin.strip()
]

# Application definition
INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',

    # MediFind Core Applications
    'accounts.apps.AccountsConfig',
    'medicines.apps.MedicinesConfig',
    'pharmacies.apps.PharmaciesConfig',
    'inventory.apps.InventoryConfig',
    'requests_app.apps.RequestsAppConfig',
    'dashboard.apps.DashboardConfig',
]

AUTH_USER_MODEL = 'accounts.User'

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'config.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'accounts.context_processors.user_notifications_count',
                'accounts.context_processors.demo_mode',
                'accounts.context_processors.map_settings',
            ],
        },
    },
]

WSGI_APPLICATION = 'config.wsgi.application'

def database_from_url(url, sslmode=''):
    """Database settings from a DATABASE_URL (e.g. Neon PostgreSQL).

    For PostgreSQL, `sslmode` is added to the connection options unless the URL already
    has its own `?sslmode=...` (the URL wins). Neon only accepts encrypted connections.
    """
    db = dj_database_url.parse(url, conn_max_age=600, conn_health_checks=True)
    if sslmode and 'postgresql' in db['ENGINE']:
        db.setdefault('OPTIONS', {}).setdefault('sslmode', sslmode)
    return db


# Database Configuration:
# In production, uses DATABASE_URL (an external PostgreSQL such as Neon, see docs/DEPLOYMENT.md).
# Without DEBUG, PostgreSQL connections require SSL (DATABASE_SSLMODE, default 'require';
# set it to 'disable' only for a local PostgreSQL without SSL).
# In local development, falls back safely to SQLite db.sqlite3.
DATABASE_URL = os.environ.get('DATABASE_URL', '').strip()
DATABASE_SSLMODE = os.environ.get('DATABASE_SSLMODE', '' if DEBUG else 'require').strip()
if DATABASE_URL:
    DATABASES = {'default': database_from_url(DATABASE_URL, DATABASE_SSLMODE)}
else:
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': BASE_DIR / 'db.sqlite3',
        }
    }

# Password validation
# https://docs.djangoproject.com/en/5.2/ref/settings/#auth-password-validators
AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]

# Internationalization
LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'Asia/Kolkata'  # Review N17: Indian users; data is still stored in UTC (USE_TZ=True)
USE_I18N = True
USE_TZ = True

# Static files (CSS, JavaScript, Images)
STATIC_URL = '/static/'
STATICFILES_DIRS = [BASE_DIR / 'static']
STATIC_ROOT = BASE_DIR / 'staticfiles'

# WhiteNoise production storage: compressed and cache-hashed assets.
# The manifest storage needs `collectstatic` first, so it is only used when
# DEBUG is off AND we are deployed (DATABASE_URL set) or USE_MANIFEST_STATIC=True.
# This keeps DEBUG=False usable locally without collectstatic (review N36).
USE_MANIFEST_STATIC = (not DEBUG) and env_bool('USE_MANIFEST_STATIC', bool(DATABASE_URL))
STORAGES = {
    'default': {
        'BACKEND': 'django.core.files.storage.FileSystemStorage',
    },
    'staticfiles': {
        'BACKEND': 'whitenoise.storage.CompressedManifestStaticFilesStorage'
        if USE_MANIFEST_STATIC
        else 'django.contrib.staticfiles.storage.StaticFilesStorage',
    },
}
# Without the manifest (local DEBUG=False), let WhiteNoise serve files straight from static/.
WHITENOISE_USE_FINDERS = not USE_MANIFEST_STATIC

# Default primary key field type
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# Items 1/2: maps open on Bapatla (Andhra Pradesh); distance choices suit small towns.
MAP_DEFAULT_CENTER = (15.9053, 80.4681)
MAP_DEFAULT_ZOOM = 11
DISTANCE_CHOICES_KM = (1, 2, 5, 10, 25)

# v3: Android app (Trusted Web Activity made with PWABuilder). /.well-known/assetlinks.json lists
# this package and the SHA-256 fingerprint(s) of its signing key(s), so the app opens without a
# browser bar. Several fingerprints are comma-separated (e.g. your upload key and Play's key).
ANDROID_PACKAGE_NAME = os.environ.get('ANDROID_PACKAGE_NAME', 'app.medifind.twa').strip()
ANDROID_SHA256_FINGERPRINTS = [
    fp.strip().upper()
    for fp in os.environ.get('ANDROID_SHA256_FINGERPRINTS', '').split(',')
    if fp.strip()
]

# Authentication URLs
LOGIN_URL = 'login'
LOGIN_REDIRECT_URL = 'dashboard'
LOGOUT_REDIRECT_URL = 'home'

# Security & Reverse Proxy Settings
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
SECURE_CONTENT_TYPE_NOSNIFF = True
# Manual testing M1: Django's default 'same-origin' sends no Referer to tile.openstreetmap.org,
# and OSM then answers 403 ("not following the tile usage policy"). This policy sends only
# the origin (never the path or query) to other sites, and nothing on an HTTPS->HTTP downgrade.
SECURE_REFERRER_POLICY = 'strict-origin-when-cross-origin'
SESSION_COOKIE_HTTPONLY = True

if not DEBUG:
    X_FRAME_OPTIONS = 'DENY'
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_SSL_REDIRECT = env_bool('SECURE_SSL_REDIRECT', True)
    SECURE_HSTS_SECONDS = int(os.environ.get('SECURE_HSTS_SECONDS', '31536000'))
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
else:
    X_FRAME_OPTIONS = 'SAMEORIGIN'
    SESSION_COOKIE_SECURE = False
    CSRF_COOKIE_SECURE = False
    SECURE_SSL_REDIRECT = False

# Email Configuration (review N6): every setting is read from the environment.
# Locally the console backend prints emails; in production set an SMTP backend.
EMAIL_BACKEND = os.environ.get(
    'EMAIL_BACKEND',
    'django.core.mail.backends.console.EmailBackend'
)
EMAIL_HOST = os.environ.get('EMAIL_HOST', '')  # empty = SMTP is not set up
EMAIL_PORT = int(os.environ.get('EMAIL_PORT', '587'))
EMAIL_USE_TLS = env_bool('EMAIL_USE_TLS', True)
EMAIL_USE_SSL = env_bool('EMAIL_USE_SSL', False)
EMAIL_HOST_USER = os.environ.get('EMAIL_HOST_USER', '')
EMAIL_HOST_PASSWORD = os.environ.get('EMAIL_HOST_PASSWORD', '')
EMAIL_TIMEOUT = int(os.environ.get('EMAIL_TIMEOUT', '10'))
DEFAULT_FROM_EMAIL = os.environ.get('DEFAULT_FROM_EMAIL', 'MediFind <noreply@localhost>')
SERVER_EMAIL = os.environ.get('SERVER_EMAIL', DEFAULT_FROM_EMAIL)

# Shown on the privacy page. Empty = the page has no "Contact" part.
CONTACT_EMAIL = os.environ.get('CONTACT_EMAIL', '').strip()

# Login rate limiting (review known #6): simple cache-based counter,
# no extra dependency. After LOGIN_RATE_LIMIT_ATTEMPTS failed logins for the
# same username and address, further attempts are blocked for LOGIN_RATE_LIMIT_WINDOW seconds.
LOGIN_RATE_LIMIT_ATTEMPTS = int(os.environ.get('LOGIN_RATE_LIMIT_ATTEMPTS', '5'))         # per IP + username
LOGIN_RATE_LIMIT_WINDOW = int(os.environ.get('LOGIN_RATE_LIMIT_WINDOW', '900'))
# Number of reverse proxies in front of the app that append to X-Forwarded-For
# (Render: 1). 0 = use REMOTE_ADDR (local development).
TRUSTED_PROXY_COUNT = int(os.environ.get('TRUSTED_PROXY_COUNT', '0'))
# Second limit: failed logins per address with any username, 0 = off. Behind a proxy it is off by
# default: Render does not document which address arrives, so it may be one that many visitors
# share, and then one person could block the login for everybody.
LOGIN_RATE_LIMIT_IP_ATTEMPTS = int(
    os.environ.get('LOGIN_RATE_LIMIT_IP_ATTEMPTS', '0' if TRUSTED_PROXY_COUNT > 0 else '20'))

# Centralized Logging Configuration
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'verbose': {
            'format': '[{asctime}] [{levelname}] [{name}] {message}',
            'style': '{',
        },
        'simple': {
            'format': '[{levelname}] {message}',
            'style': '{',
        },
    },
    'handlers': {
        'console': {
            'class': 'logging.StreamHandler',
            'formatter': 'verbose',
        },
    },
    'loggers': {
        'medfind': {
            'handlers': ['console'],
            'level': 'INFO',
            'propagate': False,
        },
        'django.request': {
            'handlers': ['console'],
            'level': 'WARNING',
            'propagate': False,
        },
        'django.security': {
            'handlers': ['console'],
            'level': 'WARNING',
            'propagate': False,
        },
    },
}
