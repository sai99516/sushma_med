from django import forms
from .models import Pharmacy

# Item 15: opening hours. Shared with the registration form (accounts/forms.py).
HOURS_HELP = "Same time for open and close = open 24 hours; closing earlier than opening = open overnight."


def time_widget():
    return forms.TimeInput(attrs={'class': 'form-control', 'type': 'time'}, format='%H:%M')


def check_hours_pair(form, cleaned_data):
    """Item 15: give both times or neither."""
    opens, closes = cleaned_data.get('opens_at'), cleaned_data.get('closes_at')
    if (opens is None) != (closes is None) and not form.errors.get('opens_at') and not form.errors.get('closes_at'):
        form.add_error('closes_at' if closes is None else 'opens_at', "Give both the opening and the closing time, or neither.")


class PharmacyEditForm(forms.ModelForm):
    class Meta:
        model = Pharmacy
        fields = [
            'pharmacy_name',
            'address',
            'city',
            'state',
            'pincode',
            'phone_number',
            'latitude',
            'longitude',
            'opens_at',
            'closes_at',
        ]
        help_texts = {'opens_at': HOURS_HELP}
        widgets = {
            'pharmacy_name': forms.TextInput(attrs={'class': 'form-control'}),
            'address': forms.Textarea(attrs={'class': 'form-control', 'rows': 2}),
            'city': forms.TextInput(attrs={'class': 'form-control'}),
            'state': forms.TextInput(attrs={'class': 'form-control'}),
            'pincode': forms.TextInput(attrs={'class': 'form-control'}),
            'phone_number': forms.TextInput(attrs={'class': 'form-control'}),
            'latitude': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.000001'}),
            'longitude': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.000001'}),
            'opens_at': time_widget(),
            'closes_at': time_widget(),
        }

    def clean(self):
        cleaned_data = super().clean()
        check_hours_pair(self, cleaned_data)
        return cleaned_data
