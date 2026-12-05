from django import forms
from medicines.models import Medicine
from .models import Inventory, StockReport

# Item 5: the MRP input used by the add and edit forms.
PRICE_LABEL = 'MRP per unit (₹, optional)'
PRICE_HELP = "Maximum retail price per unit in rupees. Leave empty if you do not want to show a price."


def price_widget():
    return forms.NumberInput(attrs={
        'class': 'form-control',
        'min': '0',
        'step': '0.01',
        'placeholder': 'e.g. 32.50',
    })


# v3 features 6 and 7: minimum stock and expiry date (both optional).
EXTRA_FIELDS = ['min_quantity', 'expiry_date']
EXTRA_LABELS = {'min_quantity': 'Minimum stock (optional)', 'expiry_date': 'Expiry date (optional)'}


def extra_widgets():
    return {
        'min_quantity': forms.NumberInput(attrs={'class': 'form-control', 'min': '0', 'placeholder': 'e.g. 10'}),
        'expiry_date': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}, format='%Y-%m-%d'),
    }


class InventoryAddForm(forms.ModelForm):
    medicine = forms.ModelChoiceField(
        # Item 29: Schedule X medicines can never be stocked on MediFind.
        queryset=Medicine.objects.filter(is_active=True).exclude(
            schedule=Medicine.SCHEDULE_X
        ).order_by('medicine_name'),
        widget=forms.Select(attrs={'class': 'form-select'}),
        label="Select Medicine from Master Catalogue"
    )

    class Meta:
        model = Inventory
        fields = ['medicine', 'quantity', 'price'] + EXTRA_FIELDS
        labels = {'quantity': 'Set quantity', 'price': PRICE_LABEL, **EXTRA_LABELS}
        help_texts = {'price': PRICE_HELP}
        widgets = {
            'quantity': forms.NumberInput(attrs={
                'class': 'form-control',
                'min': '0',
                'placeholder': 'Enter stock units'
            }),
            'price': price_widget(),
            **extra_widgets(),
        }

    def clean_quantity(self):
        qty = self.cleaned_data.get('quantity')
        if qty is not None and qty < 0:
            raise forms.ValidationError("Stock quantity cannot be negative.")
        return qty


class InventoryEditForm(forms.ModelForm):
    class Meta:
        model = Inventory
        fields = ['quantity', 'price'] + EXTRA_FIELDS
        labels = {'price': PRICE_LABEL, **EXTRA_LABELS}
        help_texts = {'price': PRICE_HELP}
        widgets = {
            'quantity': forms.NumberInput(attrs={
                'class': 'form-control',
                'min': '0',
                'placeholder': 'Enter stock units'
            }),
            'price': price_widget(),
            **extra_widgets(),
        }

    def clean_quantity(self):
        qty = self.cleaned_data.get('quantity')
        if qty is not None and qty < 0:
            raise forms.ValidationError("Stock quantity cannot be negative.")
        return qty


class StockUploadForm(forms.Form):
    """Item 22: one CSV file with the columns medicine_name,strength,quantity,price."""
    MAX_BYTES = 1024 * 1024  # 1 MB

    csv_file = forms.FileField(
        label="Stock file (.csv)",
        widget=forms.ClearableFileInput(attrs={'class': 'form-control', 'accept': '.csv,text/csv'}),
    )

    def clean_csv_file(self):
        f = self.cleaned_data['csv_file']
        if not f.name.lower().endswith('.csv'):
            raise forms.ValidationError("Please upload a .csv file.")
        if f.size > self.MAX_BYTES:
            raise forms.ValidationError("The file is too big (maximum 1 MB).")
        return f


class StockReportForm(forms.Form):
    """v3 feature 5: "Report wrong stock"."""
    reason = forms.ChoiceField(
        choices=StockReport.REASON_CHOICES,
        widget=forms.Select(attrs={'class': 'form-select'}),
        label="What was wrong?",
    )
    note = forms.CharField(
        required=False,
        max_length=StockReport.MAX_NOTE_LENGTH,
        widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 3,
                                     'placeholder': 'Optional, e.g. "Visited at 5 PM, they had none."'}),
        label="Note (optional)",
    )
