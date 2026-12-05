import datetime

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone
from medicines.models import Medicine
from pharmacies.models import Pharmacy

# v3 feature 7: "expiring soon" window shown to the owner.
EXPIRY_WARNING_DAYS = 30


def not_expired_q(prefix=''):
    """v3 feature 7: stock rows that are not expired (no date, or expiry today or later)."""
    today = timezone.localdate()
    return models.Q(**{f'{prefix}expiry_date__isnull': True}) | models.Q(**{f'{prefix}expiry_date__gte': today})


class InventoryQuerySet(models.QuerySet):
    def not_expired(self):
        """v3 feature 7: expired stock is never shown to the public and cannot be requested."""
        return self.filter(not_expired_q())


class Inventory(models.Model):
    STATUS_CHOICES = (
        ('IN_STOCK', 'In Stock'),
        ('LOW_STOCK', 'Low Stock (1–10 units)'),
        ('OUT_OF_STOCK', 'Out of Stock'),
    )

    pharmacy = models.ForeignKey(
        Pharmacy,
        on_delete=models.CASCADE,
        related_name='inventories'
    )
    medicine = models.ForeignKey(
        Medicine,
        on_delete=models.CASCADE,
        related_name='pharmacy_inventories'
    )
    quantity = models.PositiveIntegerField(
        default=0,
        validators=[MinValueValidator(0, message="Stock quantity cannot be negative.")]
    )
    availability_status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default='OUT_OF_STOCK',
        db_index=True
    )
    # Item 5: maximum retail price per unit, as reported by the pharmacy (optional).
    price = models.DecimalField(
        max_digits=8, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(0, message="Price cannot be negative.")],
        verbose_name="MRP (Rs.)",
    )
    # v3 feature 6: owner's own minimum for this item (empty = no alert).
    min_quantity = models.PositiveIntegerField(
        null=True, blank=True, verbose_name="Minimum stock",
        help_text="You see an alert on your dashboard when the quantity falls below this.",
    )
    # v3 feature 7: earliest expiry date of the stock on the shelf (one date per row).
    expiry_date = models.DateField(
        null=True, blank=True, verbose_name="Expiry date",
        help_text="Earliest expiry date of this stock. Expired stock is hidden from customers.",
    )
    updated_at = models.DateTimeField(auto_now=True, db_index=True)

    objects = InventoryQuerySet.as_manager()

    class Meta:
        verbose_name = "Inventory Item"
        verbose_name_plural = "Inventory Items"
        unique_together = ('pharmacy', 'medicine')
        ordering = ['-updated_at']
        indexes = [
            models.Index(fields=['pharmacy', 'availability_status'], name='inv_pharm_status_idx'),
            models.Index(fields=['pharmacy', '-updated_at'], name='inv_pharm_updated_idx'),
            models.Index(fields=['availability_status', '-updated_at'], name='inv_status_updated_idx'),
        ]

    def clean(self):
        super().clean()
        if self.quantity is not None and self.quantity < 0:
            raise ValidationError({'quantity': "Stock quantity cannot be negative."})

    def save(self, *args, **kwargs):
        # Auto-compute status on save
        if self.quantity > 10:
            self.availability_status = 'IN_STOCK'
        elif self.quantity > 0:
            self.availability_status = 'LOW_STOCK'
        else:
            self.availability_status = 'OUT_OF_STOCK'
        self.full_clean()
        # Item 16: was this row empty (0 units or new) before this save?
        old_quantity = None
        if self.pk:
            old_quantity = Inventory.objects.filter(pk=self.pk).values_list('quantity', flat=True).first()
        was_empty = not old_quantity  # None (new row) or 0
        super().save(*args, **kwargs)
        if was_empty and self.quantity > 0:
            from requests_app.services import send_back_in_stock_alerts  # local import: avoids a circular import
            send_back_in_stock_alerts(self)

    def __str__(self):
        return f"{self.medicine.medicine_name} at {self.pharmacy.pharmacy_name}: {self.quantity} ({self.get_availability_status_display()})"

    @property
    def is_expired(self):
        """v3 feature 7."""
        return self.expiry_date is not None and self.expiry_date < timezone.localdate()

    @property
    def expires_soon(self):
        """v3 feature 7: not expired yet, but expires within EXPIRY_WARNING_DAYS."""
        if self.expiry_date is None or self.is_expired:
            return False
        return self.expiry_date <= timezone.localdate() + datetime.timedelta(days=EXPIRY_WARNING_DAYS)

    @property
    def is_below_minimum(self):
        """v3 feature 6."""
        return self.min_quantity is not None and self.quantity < self.min_quantity

    # Review N20: ONE freshness rule used everywhere (public pages, pharmacy
    # pages, map pins). Up to 24h = FRESH; 24-48h = MODERATE; over 48h = STALE.
    # Anything older than 24h is "stale" in the sense that customers should
    # confirm with the pharmacy before visiting.
    FRESH_HOURS = 24
    STALE_HOURS = 48

    @property
    def freshness_tier(self):
        if not self.updated_at:
            return 'STALE'
        elapsed = timezone.now() - self.updated_at
        if elapsed <= datetime.timedelta(hours=self.FRESH_HOURS):
            return 'FRESH'
        elif elapsed <= datetime.timedelta(hours=self.STALE_HOURS):
            return 'MODERATE'
        return 'STALE'

    @property
    def is_stale(self):
        """True when the last pharmacy report is older than 24 hours (same rule as freshness_tier)."""
        return self.freshness_tier != 'FRESH'

    @property
    def freshness_label(self):
        """Pharmacy-reported wording (review known #4): never claims live or verified stock."""
        tier = self.freshness_tier
        if tier == 'FRESH':
            return 'Pharmacy-reported · updated within 24h'
        elif tier == 'MODERATE':
            return 'Pharmacy-reported · updated 24–48h ago · confirm before visiting'
        return 'Pharmacy-reported · updated over 48h ago · confirm before visiting'


class StockReport(models.Model):
    """v3 feature 5: a customer says the shown stock is wrong. The admin sees it; the owner is told."""
    REASON_NOT_AVAILABLE = 'NOT_AVAILABLE'
    REASON_CHOICES = (
        (REASON_NOT_AVAILABLE, 'Shop did not have it'),
        ('WRONG_PRICE', 'Price is wrong'),
        ('EXPIRED', 'Stock was expired'),
        ('OTHER', 'Something else'),
    )
    MAX_NOTE_LENGTH = 300

    inventory = models.ForeignKey(Inventory, on_delete=models.CASCADE, related_name='reports')
    reporter = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='stock_reports')
    reason = models.CharField(max_length=20, choices=REASON_CHOICES, default=REASON_NOT_AVAILABLE)
    note = models.CharField(max_length=MAX_NOTE_LENGTH, blank=True)
    is_resolved = models.BooleanField(default=False, db_default=False, db_index=True)
    resolved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+'
    )
    resolved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        verbose_name = "Stock report"
        verbose_name_plural = "Stock reports"
        ordering = ['is_resolved', '-created_at']

    def __str__(self):
        return f"Report #{self.pk}: {self.inventory} ({self.get_reason_display()})"
