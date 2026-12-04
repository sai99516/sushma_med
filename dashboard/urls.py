from django.urls import path
from . import exports, views

urlpatterns = [
    # Item 27: CSV downloads (kind = pharmacies, users or requests; anything else is 404).
    path('admin-portal/export/<slug:kind>.csv', exports.admin_export_view, name='admin_export'),
    path('', views.dashboard_dispatcher_view, name='dashboard'),
    path('customer/', views.customer_dashboard_view, name='customer_dashboard'),
    path('pharmacy/', views.pharmacy_dashboard_view, name='pharmacy_dashboard'),
    path('admin-portal/', views.admin_dashboard_view, name='admin_dashboard'),
]
