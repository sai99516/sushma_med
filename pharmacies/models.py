from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from accounts.validators import validate_phone_number, validate_pincode

MAX_DELIVERY_RADIUS_KM = 50


class Pharmacy(models.Model):
    # Review N18: explicit approval status. `is_approved` is kept in sync
    # (True only when APPROVED) so existing public filters keep working.
    STATUS_PENDING = 'PENDING'
    STATUS_APPROVED = 'APPROVED'
    STATUS_REVOKED = 'REVOKED'
    APPROVAL_STATUS_CHOICES = (
        (STATUS_PENDING, 'Pending Approval'),
        (STATUS_APPROVED, 'Approved'),
        (STATUS_REVOKED, 'Revoked'),
    )
    # Review known #5: changing any of these sends an approved pharmacy back to PENDING.
    SENSITIVE_FIELDS = ('pharmacy_name', 'address', 'city', 'pincode', 'latitude', 'longitude')

    # Review N11: one owner manages exactly one pharmacy.
    owner = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='pharmacy'
    )
    pharmacy_name = models.CharField(
        max_length=200,
        db_index=True,
        verbose_name="Pharmacy Name"
    )
    registration_number = models.CharField(
        max_length=100,
        unique=True,
        db_index=True,
        verbose_name="Registration / License Number"
    )
    address = models.TextField(verbose_name="Street Address")
    city = models.CharField(max_length=100, db_index=True)
    state = models.CharField(max_length=100)
    pincode = models.CharField(max_length=20, db_index=True, validators=[validate_pincode])
    phone_number = models.CharField(max_length=20, validators=[validate_phone_number])
    latitude = models.DecimalField(
        max_digits=9,
        decimal_places=6,
        null=True,
        blank=True,
        validators=[MinValueValidator(-90), MaxValueValidator(90)],
        help_text="Latitude coordinate for map display (-90 to 90)"
    )
    longitude = models.DecimalField(
        max_digits=9,
        decimal_places=6,
        null=True,
        blank=True,
        validators=[MinValueValidator(-180), MaxValueValidator(180)],
        help_text="Longitude coordinate for map display (-180 to 180)"
    )
    # Item 15: one opening time per day. closes_at before opens_at means open overnight;
    # both equal means open 24 hours. Empty = hours not given.
    opens_at = models.TimeField(null=True, blank=True, verbose_name="Opens at")
    closes_at = models.TimeField(null=True, blank=True, verbose_name="Closes at")
    # v3 feature 4: "Closed today" switch. Holds the date it was switched on, so it turns
    # itself off the next day (no scheduled job needed).
    closed_on = models.DateField(null=True, blank=True, verbose_name="Closed on")
    # v3 feature 1: home delivery by the pharmacy itself (cash on delivery).
    # db_default keeps the old code working during the deploy switch-over.
    delivers = models.BooleanField(default=False, db_default=False, verbose_name="Home delivery")
    delivery_radius_km = models.PositiveSmallIntegerField(
        null=True, blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(MAX_DELIVERY_RADIUS_KM)],
        verbose_name="Delivery radius (km)",
    )
    is_approved = models.BooleanField(
        default=False,
        db_index=True,
        verbose_name="Admin Approval Status"
    )
    approval_status = models.CharField(
        max_length=10,
        choices=APPROVAL_STATUS_CHOICES,
        default=STATUS_PENDING,
        db_index=True,
        verbose_name="Approval Workflow Status"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Pharmacy"
        verbose_name_plural = "Pharmacies"
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['is_approved', 'city'], name='pharm_appr_city_idx'),
            models.Index(fields=['is_approved', 'pincode'], name='pharm_appr_pincode_idx'),
            models.Index(fields=['is_approved', '-created_at'], name='pharm_appr_created_idx'),
        ]

    # Snapshot of the approval fields as last loaded/saved. New objects start
    # from the field defaults; from_db() records the stored values.
    _loaded_approval = (False, STATUS_PENDING)

    @classmethod
    def from_db(cls, db, field_names, values):
        instance = super().from_db(db, field_names, values)
        # __dict__ lookup avoids an extra query if a field was deferred.
        instance._loaded_approval = (
            instance.__dict__.get('is_approved'), instance.__dict__.get('approval_status')
        )
        return instance

    def refresh_from_db(self, *args, **kwargs):
        super().refresh_from_db(*args, **kwargs)
        self._loaded_approval = (self.__dict__.get('is_approved'), self.__dict__.get('approval_status'))

    def _sync_approval_fields(self):
        """Keeps is_approved and approval_status consistent whichever one was changed."""
        loaded_is_approved, loaded_status = self._loaded_approval
        if self.approval_status != loaded_status:
            self.is_approved = self.approval_status == self.STATUS_APPROVED
        elif self.is_approved != loaded_is_approved:
            if self.is_approved:
                self.approval_status = self.STATUS_APPROVED
            elif loaded_status == self.STATUS_APPROVED:
                self.approval_status = self.STATUS_REVOKED
            else:
                self.approval_status = self.STATUS_PENDING
        else:
            self.is_approved = self.approval_status == self.STATUS_APPROVED

    def save(self, *args, **kwargs):
        self._sync_approval_fields()
        update_fields = kwargs.get('update_fields')
        if update_fields is not None and ({'is_approved', 'approval_status'} & set(update_fields)):
            kwargs['update_fields'] = set(update_fields) | {'is_approved', 'approval_status'}
        super().save(*args, **kwargs)
        self._loaded_approval = (self.is_approved, self.approval_status)

    def is_open_at(self, time_of_day):
        """True/False for a given time, or None when hours are not set."""
        if self.opens_at is None or self.closes_at is None:
            return None
        if self.opens_at == self.closes_at:
            return True  # open 24 hours
        if self.opens_at < self.closes_at:
            return self.opens_at <= time_of_day < self.closes_at
        return time_of_day >= self.opens_at or time_of_day < self.closes_at  # overnight

    @property
    def is_closed_today(self):
        """v3 feature 4: the owner switched on "Closed today" for today's date."""
        from django.utils import timezone
        return self.closed_on is not None and self.closed_on == timezone.localdate()

    @property
    def is_open_now(self):
        from django.utils import timezone
        if self.is_closed_today:
            return False
        return self.is_open_at(timezone.localtime().time())

    @property
    def is_demo(self):
        """
        Made-up shop from seed_data. Its owner password is public, so what a customer sends is not
        private. The registration number counts too: a demo owner can change the name, not the number.
        """
        return self.pharmacy_name.startswith('[DEMO]') or self.registration_number.startswith('DEMO-')

    @property
    def offers_delivery(self):
        """v3 feature 1: delivers, with a radius and a map location to measure from."""
        from .services import is_valid_coordinate
        return bool(self.delivers and self.delivery_radius_km
                    and is_valid_coordinate(self.latitude, self.longitude))

    def delivery_distance_km(self, lat, lng):
        """Straight-line km from the shop to (lat, lng), or None when either point is missing."""
        from .services import calculate_haversine_distance, is_valid_coordinate
        if not is_valid_coordinate(lat, lng) or not is_valid_coordinate(self.latitude, self.longitude):
            return None
        return calculate_haversine_distance(self.latitude, self.longitude, lat, lng)

    def delivers_to(self, lat, lng):
        """v3 feature 2: True when the shop delivers and (lat, lng) is inside its radius."""
        if not self.offers_delivery:
            return False
        distance = self.delivery_distance_km(lat, lng)
        return distance is not None and distance <= self.delivery_radius_km

    @property
    def is_24_hours(self):
        return self.opens_at is not None and self.opens_at == self.closes_at

    @property
    def whatsapp_number(self):
        """Item 13: digits for a wa.me link (adds India code 91 to a 10-digit number)."""
        digits = ''.join(ch for ch in self.phone_number if ch.isdigit())
        if len(digits) == 10:
            digits = '91' + digits
        return digits if len(digits) == 12 and digits.startswith('91') else ''

    @property
    def is_revoked(self):
        return self.approval_status == self.STATUS_REVOKED

    @property
    def is_pending(self):
        return self.approval_status == self.STATUS_PENDING

    def __str__(self):
        return f"{self.pharmacy_name} - {self.city} ({self.get_approval_status_display()})"


class PharmacyApprovalLog(models.Model):
    """F5: one row per approval status change (who, when, from/to status, optional reason)."""
    pharmacy = models.ForeignKey(Pharmacy, on_delete=models.CASCADE, related_name='approval_logs')
    from_status = models.CharField(max_length=10, choices=Pharmacy.APPROVAL_STATUS_CHOICES)
    to_status = models.CharField(max_length=10, choices=Pharmacy.APPROVAL_STATUS_CHOICES)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+'
    )
    reason = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        verbose_name = "Approval history entry"
        verbose_name_plural = "Approval history"
        ordering = ['-created_at', '-pk']

    def __str__(self):
        return f"{self.pharmacy.pharmacy_name}: {self.from_status} -> {self.to_status}"


def open_now_q(prefix=''):
    """
    v3 feature 3: database filter for "open now" (same rules as Pharmacy.is_open_now).
    `prefix` is the path to the pharmacy, e.g. 'pharmacy__' from Inventory.
    Shops without opening hours are left out (unknown), and so are shops closed today.
    """
    from django.utils import timezone
    now = timezone.localtime().time()
    today = timezone.localdate()

    def f(name):
        return f'{prefix}{name}'

    closes = models.F(f('closes_at'))
    has_hours = models.Q(**{f('opens_at') + '__isnull': False, f('closes_at') + '__isnull': False})
    all_day = models.Q(**{f('opens_at'): closes})
    same_day = models.Q(**{f('opens_at') + '__lt': closes, f('opens_at') + '__lte': now, f('closes_at') + '__gt': now})
    overnight = models.Q(**{f('opens_at') + '__gt': closes}) & (
        models.Q(**{f('opens_at') + '__lte': now}) | models.Q(**{f('closes_at') + '__gt': now})
    )
    return has_hours & ~models.Q(**{f('closed_on'): today}) & (all_day | same_day | overnight)


class FavouritePharmacy(models.Model):
    """v3 feature 8: a customer's saved shops."""
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='favourite_pharmacies'
    )
    pharmacy = models.ForeignKey(Pharmacy, on_delete=models.CASCADE, related_name='favourited_by')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Favourite pharmacy"
        verbose_name_plural = "Favourite pharmacies"
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(fields=['customer', 'pharmacy'], name='unique_favourite_pharmacy'),
        ]

    def __str__(self):
        return f"{self.customer.username} -> {self.pharmacy.pharmacy_name}"
