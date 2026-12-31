from django.db import models
from django.db.models.functions import Lower

class Medicine(models.Model):
    CATEGORY_CHOICES = (
        ('Antibiotics', 'Antibiotics'),
        ('Analgesics & Pain Relief', 'Analgesics & Pain Relief'),
        ('Antipyretic', 'Antipyretic (Fever)'),
        ('Antidiabetic', 'Antidiabetic'),
        ('Cardiovascular', 'Cardiovascular (Heart & BP)'),
        ('Respiratory & Anti-Allergic', 'Respiratory & Anti-Allergic'),
        ('Gastrointestinal', 'Gastrointestinal & Antacids'),
        ('Dermatology', 'Dermatology & Skin Care'),
        ('Vitamins & Supplements', 'Vitamins & Supplements'),
        ('Neurology & Psychiatry', 'Neurology & Psychiatry'),
        ('Other', 'Other Healthcare Products'),
    )

    DOSAGE_FORM_CHOICES = (
        ('Tablet', 'Tablet'),
        ('Capsule', 'Capsule'),
        ('Syrup', 'Syrup / Liquid Suspension'),
        ('Injection', 'Injection / Vial'),
        ('Ointment', 'Ointment / Cream / Gel'),
        ('Drops', 'Eye / Ear / Nasal Drops'),
        ('Inhaler', 'Inhaler / Respirator Solution'),
        ('Powder', 'Powder / Granules'),
    )

    medicine_name = models.CharField(
        max_length=200,
        db_index=True,
        verbose_name="Brand / Medicine Name"
    )
    generic_name = models.CharField(
        max_length=200,
        db_index=True,
        verbose_name="Generic / Chemical Name"
    )
    strength = models.CharField(
        max_length=100,
        help_text="e.g. 500mg, 10ml, 250mcg, 1g"
    )
    dosage_form = models.CharField(
        max_length=100,
        choices=DOSAGE_FORM_CHOICES,
        default='Tablet',
        db_index=True
    )
    category = models.CharField(
        max_length=100,
        choices=CATEGORY_CHOICES,
        db_index=True,
        default='Other'
    )
    description = models.TextField(blank=True, help_text="Therapeutic purpose or instructions")
    # Item 28/29: Indian drug schedule. H and H1 need a prescription (badge only, no promotion).
    # Schedule X (strong narcotic/psychotropic drugs) is never listed: the catalogue form refuses it.
    SCHEDULE_OTC = 'OTC'
    SCHEDULE_H = 'H'
    SCHEDULE_H1 = 'H1'
    SCHEDULE_X = 'X'
    SCHEDULE_CHOICES = (
        (SCHEDULE_OTC, 'No prescription needed (OTC)'),
        (SCHEDULE_H, 'Schedule H (prescription needed)'),
        (SCHEDULE_H1, 'Schedule H1 (prescription needed)'),
        (SCHEDULE_X, 'Schedule X (not allowed on MediFind)'),
    )
    schedule = models.CharField(
        max_length=3,
        choices=SCHEDULE_CHOICES,
        default=SCHEDULE_OTC,
        verbose_name="Drug schedule",
    )
    # Archive flag: inactive medicines are hidden from public search and the add-stock form.
    is_active = models.BooleanField(
        default=True,
        db_index=True,
        verbose_name="Active (visible in search)",
        help_text="Untick to archive this medicine instead of deleting it."
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Medicine"
        verbose_name_plural = "Medicines"
        ordering = ['medicine_name']
        indexes = [
            models.Index(fields=['category', 'medicine_name'], name='med_cat_name_idx'),
            models.Index(fields=['dosage_form', 'category'], name='med_dosage_cat_idx'),
        ]
        # Review N28: no duplicate catalogue entries (case-insensitive name + strength, same form).
        constraints = [
            models.UniqueConstraint(
                Lower('medicine_name'), Lower('strength'), 'dosage_form',
                name='unique_medicine_name_strength_form',
                violation_error_message="A medicine with this name, strength and dosage form already exists.",
            ),
        ]

    @property
    def needs_prescription(self):
        return self.schedule in (self.SCHEDULE_H, self.SCHEDULE_H1)

    def __str__(self):
        return f"{self.medicine_name} ({self.strength}) - {self.dosage_form}"


class SearchLog(models.Model):
    """Items 21/25: one row per medicine search. No user is stored (privacy)."""
    query = models.CharField(max_length=200, db_index=True)
    city = models.CharField(max_length=100, blank=True)
    in_stock_results = models.PositiveIntegerField(default=0)
    # Example search from seed_data: only these are refreshed on a deploy, real searches never.
    # db_default keeps the old code working during the deploy switch-over.
    is_demo = models.BooleanField(default=False, db_default=False)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.query} ({self.city or 'any town'}): {self.in_stock_results} in stock"
