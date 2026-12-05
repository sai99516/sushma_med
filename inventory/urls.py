from django.urls import path
from . import views

urlpatterns = [
    path('', views.inventory_list_view, name='inventory_list'),
    path('add/', views.inventory_add_view, name='inventory_add'),
    path('<int:pk>/edit/', views.inventory_edit_view, name='inventory_edit'),
    path('<int:pk>/delete/', views.inventory_delete_view, name='inventory_delete'),
    path('<int:pk>/quick/', views.inventory_quick_update_view, name='inventory_quick_update'),  # Item 20
    path('upload/', views.inventory_upload_view, name='inventory_upload'),  # Item 22
    path('upload/sample.csv', views.inventory_upload_template_view, name='inventory_upload_template'),
    path('<int:pk>/report/', views.report_stock_view, name='report_stock'),  # v3 feature 5
    path('reports/', views.admin_stock_reports_view, name='admin_stock_reports'),
    path('reports/<int:pk>/resolve/', views.admin_resolve_stock_report_view, name='admin_resolve_stock_report'),
]
