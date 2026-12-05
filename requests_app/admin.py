from django.contrib import admin
from .models import AvailabilityRequest, Notification

@admin.register(AvailabilityRequest)
class AvailabilityRequestAdmin(admin.ModelAdmin):
    list_display = ('id', 'customer', 'pharmacy', 'medicine', 'quantity_requested', 'status',
                    'available_quantity', 'cancel_reason', 'is_delivery', 'created_at')
    list_filter = ('status', 'cancel_reason', 'is_delivery', 'pharmacy__city')
    # v3 privacy: the delivery address, phone and location are for the shop and the customer only.
    # PrescriptionImage is deliberately NOT registered in the admin.
    exclude = ('delivery_address', 'delivery_phone', 'delivery_lat', 'delivery_lng')
    search_fields = ('customer__username', 'pharmacy__pharmacy_name', 'medicine__medicine_name')

@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ('id', 'user', 'message', 'is_read', 'created_at')
    list_filter = ('is_read',)
    search_fields = ('user__username', 'message')
