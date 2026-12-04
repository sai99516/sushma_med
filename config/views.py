"""
App shell views: install as an app (Item 7), weak internet (Item 9) and privacy (Item 31).

These pages need no login and no database.
"""
from django.conf import settings
from django.shortcuts import render
from django.templatetags.static import static
from django.urls import reverse
from django.views.decorators.cache import cache_control
from django.views.decorators.http import require_GET

# Item 9: bump this when sw.js itself changes, so old caches are deleted.
SW_CACHE_VERSION = 'medifind-v1'

# Item 9: static files saved on install, so the offline page always looks right.
PRECACHE_STATIC_FILES = [
    'css/styles.css',
    'js/app.js',
    'js/map_popup.js',
    'images/medifind-icon.svg',
    'images/favicon.svg',
    'images/favicon-192x192.png',
    'images/icon-512.png',
]


@require_GET
def manifest_view(request):
    """Item 7: web app manifest. A view (not a static file) so icon URLs use {% static %}."""
    return render(request, 'pwa/manifest.webmanifest', content_type='application/manifest+json')


@require_GET
@cache_control(no_cache=True)
def service_worker_view(request):
    """
    Item 9: the service worker. It is served from /sw.js (not /static/) so it can
    control every page. no-cache: the browser checks for a new version every time.
    """
    response = render(request, 'pwa/sw.js', {
        'cache_name': SW_CACHE_VERSION,
        'offline_url': reverse('offline'),
        'static_prefix': settings.STATIC_URL,
        'precache_urls': [static(name) for name in PRECACHE_STATIC_FILES],
    }, content_type='application/javascript')
    response['Service-Worker-Allowed'] = '/'
    return response


@require_GET
def offline_view(request):
    """Item 9: shown by the service worker when a page cannot load. Same for every user."""
    return render(request, 'offline.html')


def privacy_view(request):
    """Item 31: privacy notice in plain words (India DPDP Act 2023)."""
    return render(request, 'privacy.html')
