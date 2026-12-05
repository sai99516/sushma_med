from django.contrib import admin
from .models import Inventory, StockReport

@admin.register(Inventory)
class InventoryAdmin(admin.ModelAdmin):
    list_display = ('pharmacy', 'medicine', 'quantity', 'price', 'availability_status', 'min_quantity', 'expiry_date', 'updated_at')  # Item 5, v3
    list_filter = ('availability_status', 'pharmacy__city')
    search_fields = ('pharmacy__pharmacy_name', 'medicine__medicine_name', 'medicine__generic_name')


@admin.register(StockReport)
class StockReportAdmin(admin.ModelAdmin):
    """v3 feature 5."""
    list_display = ('id', 'inventory', 'reason', 'reporter', 'is_resolved', 'created_at')
    list_filter = ('is_resolved', 'reason')
    search_fields = ('inventory__pharmacy__pharmacy_name', 'inventory__medicine__medicine_name', 'reporter__username')
