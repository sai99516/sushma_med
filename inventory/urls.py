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
]
