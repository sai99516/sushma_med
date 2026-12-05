from django.urls import path
from . import views

urlpatterns = [
    path('create/<int:pharmacy_id>/<int:medicine_id>/', views.create_request_view, name='create_request'),
    path('my-requests/', views.customer_requests_list_view, name='customer_requests'),
    path('pharmacy-inbox/', views.pharmacy_inbox_view, name='pharmacy_inbox'),
    path('<int:pk>/respond/', views.respond_request_view, name='respond_request'),
    path('<int:pk>/', views.request_detail_view, name='request_detail'),  # v3
    path('<int:pk>/delivery/', views.delivery_step_view, name='delivery_step'),  # v3 feature 2
    path('<int:pk>/prescription/', views.prescription_image_view, name='prescription_image'),  # v3 feature 10
    path('<int:pk>/cancel/', views.cancel_request_view, name='cancel_request'),
    # Item 16: back-in-stock alerts (POST only, customers only)
    path('alerts/<int:medicine_id>/add/', views.stock_alert_add_view, name='stock_alert_add'),
    path('alerts/<int:medicine_id>/remove/', views.stock_alert_remove_view, name='stock_alert_remove'),
]
