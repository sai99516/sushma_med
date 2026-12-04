from django.contrib import admin
from .forms import MedicineForm
from .models import Medicine

@admin.register(Medicine)
class MedicineAdmin(admin.ModelAdmin):
    # Item 29: the Django admin uses the same form, so it also refuses Schedule X.
    form = MedicineForm
    list_display = ('medicine_name', 'generic_name', 'strength', 'dosage_form', 'category', 'schedule', 'is_active', 'created_at')
    list_filter = ('category', 'dosage_form', 'schedule', 'is_active')
    search_fields = ('medicine_name', 'generic_name', 'strength')
