from django.contrib import admin
from django.contrib.admin.views.decorators import staff_member_required
from django.urls import include, path
from dashboard.views import home_view
from . import views as shell_views

# Django admin has no login limit of its own, so /admin/login/ sends everybody who is not staff to the
# normal login page, which has one. After the login, staff come back to /admin/.
admin.site.login = staff_member_required(admin.site.login, login_url='login')

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', home_view, name='home'),
    # Items 7, 9, 31: app shell pages (install as app, offline support, privacy)
    path('favicon.ico', shell_views.favicon_view, name='favicon'),  # v3.0.1: no 404 in the logs
    path('manifest.webmanifest', shell_views.manifest_view, name='manifest'),
    path('sw.js', shell_views.service_worker_view, name='service_worker'),
    path('.well-known/assetlinks.json', shell_views.assetlinks_view, name='assetlinks'),  # v3 Android app
    path('offline/', shell_views.offline_view, name='offline'),
    path('privacy/', shell_views.privacy_view, name='privacy'),
    path('accounts/', include('accounts.urls')),
    path('medicines/', include('medicines.urls')),
    path('pharmacies/', include('pharmacies.urls')),
    path('inventory/', include('inventory.urls')),
    path('requests/', include('requests_app.urls')),
    path('dashboard/', include('dashboard.urls')),
]
