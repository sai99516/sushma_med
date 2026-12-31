import logging
from datetime import timedelta
from decimal import Decimal
from typing import Any, Dict, Optional, Tuple
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from medicines.models import Medicine
from pharmacies.models import Pharmacy
from .models import AvailabilityRequest, Notification, PrescriptionImage, StockAlert

# Answers a pharmacy can give (manual testing M3 added PARTIAL).
ANSWER_STATUSES = ('CONFIRMED', 'PARTIAL', 'UNAVAILABLE')

logger = logging.getLogger('medfind')


# Review N9: simple per-customer limit on new availability requests.
REQUEST_RATE_LIMIT_COUNT = getattr(settings, 'REQUEST_RATE_LIMIT_COUNT', 10)
REQUEST_RATE_LIMIT_WINDOW_MINUTES = getattr(settings, 'REQUEST_RATE_LIMIT_WINDOW_MINUTES', 60)


def create_availability_inquiry(
    customer,
    pharmacy: Pharmacy,
    medicine: Medicine,
    quantity_requested: int,
    request_message: str = '',
    delivery: Optional[Dict[str, Any]] = None,
    prescription: Optional[Tuple[bytes, int, int]] = None,
) -> AvailabilityRequest:
    """
    Creates a new customer availability request and notifies the recipient pharmacy owner.
    Review N9/N24: the pharmacy must list the medicine (Inventory row), the customer may not
    have another PENDING request for the same pharmacy+medicine, and there is a simple
    per-customer rate limit. Everything runs in one transaction.
    v3 feature 2: `delivery` = {'address', 'phone', 'lat', 'lng'} asks for home delivery; the shop
    must deliver and the customer's location must be inside its radius.
    v3 feature 10: `prescription` = (jpeg_bytes, width, height) from compress_prescription().
    Raises ValidationError with a user-safe message when a rule is broken.
    """
    from inventory.models import Inventory

    if delivery is not None:
        if not pharmacy.offers_delivery:
            raise ValidationError("This pharmacy does not offer home delivery.")
        if pharmacy.delivery_distance_km(delivery.get('lat'), delivery.get('lng')) is None:
            raise ValidationError("Use your location so we can check that you are inside the delivery area.")
        if not pharmacy.delivers_to(delivery['lat'], delivery['lng']):
            raise ValidationError(
                f"You are outside this pharmacy's delivery area ({pharmacy.delivery_radius_km} km). "
                f"You can still ask and pick it up yourself."
            )

    with transaction.atomic():
        if not pharmacy.is_approved:
            raise ValidationError("This pharmacy is not accepting requests right now.")

        # v3 feature 7: expired stock cannot be requested.
        if not Inventory.objects.not_expired().filter(pharmacy=pharmacy, medicine=medicine).exists():
            raise ValidationError("This pharmacy does not list this medicine, so it cannot be requested here.")

        # Lock the customer row so two parallel submits cannot both pass the checks below.
        get_user_model().objects.select_for_update().filter(pk=customer.pk).first()

        if AvailabilityRequest.objects.filter(
            customer=customer, pharmacy=pharmacy, medicine=medicine, status='PENDING'
        ).exists():
            raise ValidationError(
                "You already have a pending request for this medicine at this pharmacy. "
                "Please wait for the pharmacy to answer it."
            )

        since = timezone.now() - timedelta(minutes=REQUEST_RATE_LIMIT_WINDOW_MINUTES)
        recent = AvailabilityRequest.objects.filter(customer=customer, created_at__gte=since).count()
        if recent >= REQUEST_RATE_LIMIT_COUNT:
            raise ValidationError(
                "You have sent too many requests in a short time. Please try again later."
            )

        delivery_fields = {}
        if delivery is not None:
            delivery_fields = {
                'is_delivery': True,
                'delivery_address': delivery['address'],
                'delivery_phone': delivery['phone'],
                'delivery_lat': round(Decimal(str(delivery['lat'])), 6),
                'delivery_lng': round(Decimal(str(delivery['lng'])), 6),
            }
        req = AvailabilityRequest.objects.create(
            customer=customer,
            pharmacy=pharmacy,
            medicine=medicine,
            quantity_requested=quantity_requested,
            request_message=request_message,
            status='PENDING',
            **delivery_fields,
        )
        if prescription is not None:
            image_bytes, width, height = prescription
            PrescriptionImage.objects.create(
                request=req, image=image_bytes, size_bytes=len(image_bytes), width=width, height=height,
            )

        # Dispatch notification to pharmacy owner
        kind = "home-delivery request" if delivery is not None else "availability request"
        Notification.objects.create(
            user=pharmacy.owner,
            request=req,
            message=f"New {kind} for '{medicine.medicine_name}' ({quantity_requested} units) from {customer.username}."
        )

    purge_old_prescriptions()

    logger.info(
        "Availability request #%d created: customer='%s', pharmacy='%s', medicine='%s', qty=%d",
        req.id, customer.username, pharmacy.pharmacy_name, medicine.medicine_name, quantity_requested
    )
    return req


def get_pharmacy_inbox_counts(pharmacy: Pharmacy) -> Dict[str, int]:
    """
    Aggregates pending, confirmed, unavailable, and cancelled request counts in a single query.
    Eliminates redundant round-trips.
    """
    aggregated = AvailabilityRequest.objects.filter(pharmacy=pharmacy).aggregate(
        total=Count('id'),
        pending=Count('id', filter=Q(status='PENDING')),
        confirmed=Count('id', filter=Q(status='CONFIRMED')),
        partial=Count('id', filter=Q(status='PARTIAL')),
        unavailable=Count('id', filter=Q(status='UNAVAILABLE')),
        cancelled=Count('id', filter=Q(status='CANCELLED')),
        out_for_delivery=Count('id', filter=Q(status='OUT_FOR_DELIVERY')),
        delivered=Count('id', filter=Q(status='DELIVERED')),
    )

    return {
        'out_for_delivery_count': aggregated['out_for_delivery'] or 0,
        'delivered_count': aggregated['delivered'] or 0,
        'total_count': aggregated['total'] or 0,
        'pending_count': aggregated['pending'] or 0,
        'confirmed_count': aggregated['confirmed'] or 0,
        'partial_count': aggregated['partial'] or 0,
        'unavailable_count': aggregated['unavailable'] or 0,
        'cancelled_count': aggregated['cancelled'] or 0,
    }


def respond_to_availability_inquiry(
    request_id: int,
    pharmacy: Pharmacy,
    status: str,
    pharmacy_response: str,
    available_quantity=None,
) -> AvailabilityRequest:
    """
    Records a pharmacy's availability response and alerts the inquiring customer.
    Review N3/N4/N24: a request can be answered only once, while it is PENDING.
    The status change is a conditional UPDATE (WHERE status='PENDING') inside a
    transaction, so a parallel cancel or second answer cannot be overwritten.
    Review N19: a revoked pharmacy cannot respond.
    Manual testing M3: PARTIAL needs available_quantity between 1 and quantity_requested - 1.
    Manual testing M6: the owner's "new request" notification is marked read.
    """
    if status not in ANSWER_STATUSES:
        raise ValidationError(
            f"Invalid status transition: '{status}'. Pharmacy can only set CONFIRMED, PARTIAL or UNAVAILABLE."
        )

    if pharmacy.approval_status == Pharmacy.STATUS_REVOKED:
        raise ValidationError("Your pharmacy's approval has been revoked, so it cannot answer requests.")

    with transaction.atomic():
        req_obj = get_object_or_404(
            AvailabilityRequest.objects.select_related('customer', 'medicine'),
            pk=request_id,
            pharmacy=pharmacy
        )

        if status == 'PARTIAL':
            max_partial = req_obj.quantity_requested - 1
            if available_quantity is None or not (1 <= available_quantity <= max_partial):
                if max_partial < 1:
                    raise ValidationError(
                        "Partial availability is not possible for a request of 1 unit. Choose Confirm or Unavailable."
                    )
                raise ValidationError(f"Available quantity must be between 1 and {max_partial}.")
        else:
            available_quantity = None

        updated = AvailabilityRequest.objects.filter(
            pk=req_obj.pk, pharmacy=pharmacy, status='PENDING'
        ).update(
            status=status, pharmacy_response=pharmacy_response,
            available_quantity=available_quantity, updated_at=timezone.now(),
        )

        if updated == 0:
            req_obj.refresh_from_db(fields=['status'])
            if req_obj.status == 'CANCELLED':
                raise ValidationError("Cannot respond to a request that has already been cancelled.")
            raise ValidationError("This request has already been answered. A request can be answered only once.")

        req_obj.status = status
        req_obj.pharmacy_response = pharmacy_response
        req_obj.available_quantity = available_quantity

        mark_request_notifications_read(req_obj, pharmacy.owner)

        # Notify customer
        Notification.objects.create(
            user=req_obj.customer,
            request=req_obj,
            message=f"{pharmacy.pharmacy_name} answered your request for '{req_obj.medicine.medicine_name}': {req_obj.status_label}."
        )

    logger.info(
        "Availability request #%d responded by '%s': status=%s",
        req_obj.id, pharmacy.pharmacy_name, status
    )
    return req_obj


def mark_request_notifications_read(req_obj: AvailabilityRequest, user) -> int:
    """Manual testing M6: marks the user's unread notifications about this request as read."""
    return Notification.objects.filter(user=user, request=req_obj, is_read=False).update(is_read=True)


def cancel_availability_inquiry(request_id: int, customer) -> Tuple[bool, str]:
    """
    Cancels a pending inquiry ensuring customer ownership verification.
    Uses a conditional UPDATE so it cannot overwrite a pharmacy answer (review N4).
    """
    req_obj = get_object_or_404(AvailabilityRequest, pk=request_id, customer=customer)
    updated = AvailabilityRequest.objects.filter(
        pk=req_obj.pk, customer=customer, status='PENDING'
    ).update(
        status='CANCELLED', cancel_reason=AvailabilityRequest.CANCEL_CUSTOMER, updated_at=timezone.now()
    )
    if updated:
        logger.info("Availability request #%d cancelled by customer: %s", req_obj.id, customer.username)
        return True, f"Request #{req_obj.id} has been cancelled."
    return False, "Only pending requests can be cancelled."


def cancel_pending_requests_for_medicine(pharmacy: Pharmacy, medicine: Medicine) -> int:
    """
    F6: when a pharmacy removes a medicine from its stock, its PENDING requests for that
    medicine are cancelled (conditional update) and each customer is notified.
    Returns the number of cancelled requests.
    """
    pending = list(
        AvailabilityRequest.objects.filter(pharmacy=pharmacy, medicine=medicine, status='PENDING')
        .select_related('customer')
    )
    if not pending:
        return 0
    AvailabilityRequest.objects.filter(pk__in=[r.pk for r in pending], status='PENDING').update(
        status='CANCELLED',
        cancel_reason=AvailabilityRequest.CANCEL_STOCK_REMOVED,
        pharmacy_response='Automatically cancelled: the pharmacy no longer lists this medicine.',
        updated_at=timezone.now(),
    )
    Notification.objects.bulk_create([
        Notification(
            user=r.customer,
            request=r,
            message=(
                f"Your request for '{medicine.medicine_name}' at {pharmacy.pharmacy_name} was cancelled "
                f"because the pharmacy no longer lists this medicine."
            ),
        )
        for r in pending
    ])
    logger.info("Cancelled %d pending request(s) after stock removal: pharmacy='%s', medicine='%s'",
                len(pending), pharmacy.pharmacy_name, medicine.medicine_name)
    return len(pending)


# ---------------------------------------------------------------------------
# v3 feature 2: delivery steps set by the pharmacy
# ---------------------------------------------------------------------------

DELIVERY_STEPS = {
    # new status: (statuses it may come from, message to the customer)
    'OUT_FOR_DELIVERY': (AvailabilityRequest.DELIVERY_READY_STATUSES, "is out for delivery"),
    'DELIVERED': (('OUT_FOR_DELIVERY',), "was marked as delivered"),
}


def update_delivery_status(request_id: int, pharmacy: Pharmacy, new_status: str) -> AvailabilityRequest:
    """
    v3 feature 2: Confirmed/Partial -> Out for Delivery -> Delivered, home-delivery requests only.
    Conditional UPDATE (like the answer step), so a double click cannot skip or repeat a step.
    """
    if new_status not in DELIVERY_STEPS:
        raise ValidationError("Unknown delivery step.")
    if pharmacy.approval_status == Pharmacy.STATUS_REVOKED:
        raise ValidationError("Your pharmacy's approval has been revoked, so it cannot update requests.")
    allowed_from, wording = DELIVERY_STEPS[new_status]
    with transaction.atomic():
        req_obj = get_object_or_404(
            AvailabilityRequest.objects.select_related('customer', 'medicine'), pk=request_id, pharmacy=pharmacy
        )
        if not req_obj.is_delivery:
            raise ValidationError("This is a pickup request, not a home-delivery request.")
        updated = AvailabilityRequest.objects.filter(
            pk=req_obj.pk, pharmacy=pharmacy, is_delivery=True, status__in=allowed_from
        ).update(status=new_status, updated_at=timezone.now())
        if updated == 0:
            raise ValidationError(f"Request #{req_obj.pk} cannot move to '{dict(AvailabilityRequest.STATUS_CHOICES)[new_status]}' now.")
        req_obj.status = new_status
        Notification.objects.create(
            user=req_obj.customer,
            request=req_obj,
            message=f"Your order of '{req_obj.medicine.medicine_name}' from {pharmacy.pharmacy_name} {wording}.",
        )
    logger.info("Request #%d delivery step: %s (pharmacy '%s')", req_obj.pk, new_status, pharmacy.pharmacy_name)
    return req_obj


# ---------------------------------------------------------------------------
# v3 feature 10: prescription photos
# ---------------------------------------------------------------------------

PRESCRIPTION_KEEP_DAYS = 30
PURGE_EVERY_SECONDS = 6 * 60 * 60


def closed_request_q() -> Q:
    """Requests that are finished: delivered, unavailable, cancelled, or answered pickup requests."""
    return (
        Q(status__in=('DELIVERED', 'UNAVAILABLE', 'CANCELLED'))
        | Q(is_delivery=False, status__in=AvailabilityRequest.DELIVERY_READY_STATUSES)
    )


def old_prescriptions(days: int = PRESCRIPTION_KEEP_DAYS):
    """Photos of requests closed more than `days` ago."""
    since = timezone.now() - timedelta(days=days)
    closed_ids = AvailabilityRequest.objects.filter(closed_request_q(), updated_at__lt=since).values('pk')
    return PrescriptionImage.objects.filter(request__in=closed_ids)


def visible_prescriptions():
    """Photos that may still be shown: an old photo is hidden even before the purge deletes it."""
    return PrescriptionImage.objects.exclude(pk__in=old_prescriptions().values('pk'))


def purge_old_prescriptions(days: int = PRESCRIPTION_KEEP_DAYS) -> int:
    """Deletes photos of requests closed more than `days` ago. Cheap; runs when a request is sent."""
    deleted, _ = old_prescriptions(days).delete()
    if deleted:
        logger.info("Deleted %d old prescription photo(s)", deleted)
    return deleted


def purge_old_prescriptions_if_due() -> None:
    """
    Called by the home page and the dashboards, because the free server sleeps and cannot run a
    timer. At most once every 6 hours per server process; a failure never breaks the page.
    """
    try:
        if cache.add('prescription_purge_done', True, PURGE_EVERY_SECONDS):
            purge_old_prescriptions()
    except Exception:
        logger.exception("Could not delete old prescription photos")


def can_view_prescription(user, req_obj: AvailabilityRequest) -> bool:
    """Only the customer who sent the request and the owner of that pharmacy (not admins)."""
    if not user.is_authenticated:
        return False
    return user.pk == req_obj.customer_id or user.pk == req_obj.pharmacy.owner_id


# ---------------------------------------------------------------------------
# Item 16: back-in-stock alerts
# ---------------------------------------------------------------------------

def has_stock_alert(user, medicine: Medicine) -> bool:
    """Item 16: True when this logged-in customer already has an alert for the medicine."""
    if not (user.is_authenticated and user.is_customer):
        return False
    return StockAlert.objects.filter(customer=user, medicine=medicine).exists()


def add_stock_alert(customer, medicine: Medicine) -> bool:
    """Item 16: turns the alert on. Returns True if a new alert was created."""
    _, created = StockAlert.objects.get_or_create(customer=customer, medicine=medicine)
    return created


def remove_stock_alert(customer, medicine: Medicine) -> bool:
    """Item 16: turns the alert off. Returns True if an alert was deleted."""
    deleted, _ = StockAlert.objects.filter(customer=customer, medicine=medicine).delete()
    return deleted > 0


def send_back_in_stock_alerts(inventory) -> int:
    """Item 16: called by Inventory.save() when a row goes from 0 to more than 0 units.
    Sends one in-app notification per alert for the medicine, then deletes those alerts.
    Returns the number of notifications sent."""
    medicine = inventory.medicine
    pharmacy = inventory.pharmacy
    if not (medicine.is_active and medicine.schedule != Medicine.SCHEDULE_X and pharmacy.is_approved):
        return 0
    if inventory.is_expired:  # v3 feature 7: expired stock is not "back in stock"
        return 0
    with transaction.atomic():
        alerts = list(StockAlert.objects.filter(medicine=medicine).select_for_update())
        if not alerts:
            return 0
        message = (
            f"{medicine.medicine_name} is back in stock at {pharmacy.pharmacy_name}, "
            f"{pharmacy.city} (pharmacy-reported)."
        )
        Notification.objects.bulk_create(
            [Notification(user_id=alert.customer_id, message=message) for alert in alerts]
        )
        StockAlert.objects.filter(pk__in=[alert.pk for alert in alerts]).delete()
    logger.info("Back-in-stock alerts sent: medicine id=%d, count=%d", medicine.id, len(alerts))
    return len(alerts)
