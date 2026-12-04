from django import forms
from .models import Medicine

class MedicineForm(forms.ModelForm):
    class Meta:
        model = Medicine
        fields = ['medicine_name', 'generic_name', 'strength', 'dosage_form', 'category', 'schedule', 'description', 'is_active']
        widgets = {
            'medicine_name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. Paracetamol / Dolo 650'}),
            'generic_name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. Acetaminophen'}),
            'strength': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. 650mg'}),
            'dosage_form': forms.Select(attrs={'class': 'form-select'}),
            'category': forms.Select(attrs={'class': 'form-select'}),
            'schedule': forms.Select(attrs={'class': 'form-select'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Usage indications or warnings'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Item 29: left out = keep the current schedule (OTC for a new medicine).
        self.fields['schedule'].required = False

    def clean_schedule(self):
        # Item 29: Schedule X drugs are never listed on MediFind.
        schedule = self.cleaned_data.get('schedule') or self.instance.schedule
        if schedule == Medicine.SCHEDULE_X:
            raise forms.ValidationError("Schedule X medicines cannot be listed on MediFind.")
        return schedule
