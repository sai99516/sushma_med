import csv
import io
import logging
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, List, Optional, Tuple
from django.db import transaction
from django.db.models import Count, Q, QuerySet
from django.shortcuts import get_object_or_404
from medicines.models import Medicine
from pharmacies.models import Pharmacy
from .models import Inventory

logger = logging.getLogger('medfind')


def get_inventory_counts(pharmacy: Pharmacy) -> Dict[str, int]:
    """
    Computes stock counts for a pharmacy using a single consolidated aggregate query.
    Eliminates 3 redundant database round-trips.
    """
    aggregated = Inventory.objects.filter(pharmacy=pharmacy).aggregate(
        total=Count('id'),
        in_stock=Count('id', filter=Q(availability_status='IN_STOCK')),
        low_stock=Count('id', filter=Q(availability_status='LOW_STOCK')),
        out_stock=Count('id', filter=Q(availability_status='OUT_OF_STOCK')),
    )

    return {
        'total_count': aggregated['total'] or 0,
        'in_stock_count': aggregated['in_stock'] or 0,
        'low_stock_count': aggregated['low_stock'] or 0,
        'out_stock_count': aggregated['out_stock'] or 0,
    }


def get_filtered_inventory(
    pharmacy: Pharmacy,
    query: str = '',
    status_filter: str = '',
    sort_by: str = 'updated'
) -> QuerySet:
    """
    Retrieves inventory items for a pharmacy with optional keyword, status, and sort filters.
    Applies select_related on medicine to avoid N+1 queries.
    """
    items = Inventory.objects.filter(pharmacy=pharmacy).select_related('medicine')

    if query:
        items = items.filter(
            Q(medicine__medicine_name__icontains=query) |
            Q(medicine__generic_name__icontains=query) |
            Q(medicine__category__icontains=query)
        )

    if status_filter:
        items = items.filter(availability_status=status_filter)

    if sort_by == 'name':
        items = items.order_by('medicine__medicine_name')
    elif sort_by == 'qty_asc':
        items = items.order_by('quantity', 'medicine__medicine_name')
    elif sort_by == 'qty_desc':
        items = items.order_by('-quantity', 'medicine__medicine_name')
    else:
        items = items.order_by('-updated_at')

    return items


def add_or_update_inventory(
    pharmacy: Pharmacy,
    medicine: Medicine,
    quantity: int,
    price: Optional[Decimal] = None,
    extra: Optional[Dict[str, Any]] = None,
) -> Tuple[Inventory, bool]:
    """
    Adds a medicine to a pharmacy's inventory, or SETS (replaces, does not add to)
    the stock quantity if it is already listed (review N21). Returns (inventory_item, created).
    Item 5: the price is saved as given (None = no price shown).
    v3: `extra` sets min_quantity / expiry_date; without it (CSV upload) they stay unchanged.
    """
    extra = {k: v for k, v in (extra or {}).items() if k in ('min_quantity', 'expiry_date')}
    existing = Inventory.objects.filter(pharmacy=pharmacy, medicine=medicine).first()
    if existing:
        existing.quantity = quantity
        existing.price = price
        for field, value in extra.items():
            setattr(existing, field, value)
        existing.save()
        logger.info(
            "Inventory stock updated: pharmacy='%s', medicine='%s', new_quantity=%d",
            pharmacy.pharmacy_name, medicine.medicine_name, quantity
        )
        return existing, False

    inventory_item = Inventory(pharmacy=pharmacy, medicine=medicine, quantity=quantity, price=price, **extra)
    inventory_item.save()
    logger.info(
        "New inventory item added: pharmacy='%s', medicine='%s', quantity=%d",
        pharmacy.pharmacy_name, medicine.medicine_name, quantity
    )
    return inventory_item, True


def delete_inventory_item(pharmacy: Pharmacy, pk: int) -> Tuple[bool, str]:
    """
    Deletes an inventory record ensuring strict multi-tenant ownership scoping.
    Uses select_related('medicine') to retrieve the medicine name without secondary queries.
    """
    inventory_item = get_object_or_404(
        Inventory.objects.select_related('medicine'),
        pk=pk,
        pharmacy=pharmacy
    )
    med_name = inventory_item.medicine.medicine_name
    inventory_item.delete()
    logger.info(
        "Inventory item deleted: pharmacy='%s', medicine='%s'",
        pharmacy.pharmacy_name, med_name
    )
    return True, med_name


# Item 20: quick stock buttons in the owner's inventory list.
QUICK_ACTIONS = ('plus', 'minus', 'out')


def quick_update_stock(pharmacy: Pharmacy, pk: int, action: str) -> Inventory:
    """
    Item 20: +1, -1 or 'out of stock' (0) for one stock row of this pharmacy.
    Quantity never goes below 0. Uses .save() so the status is recomputed.
    Setting 0 does NOT cancel pending requests (only deleting a row does).
    """
    item = get_object_or_404(Inventory.objects.select_related('medicine'), pk=pk, pharmacy=pharmacy)
    if action == 'plus':
        item.quantity += 1
    elif action == 'minus':
        item.quantity = max(item.quantity - 1, 0)
    elif action == 'out':
        item.quantity = 0
    item.save()
    logger.info(
        "Quick stock update: pharmacy='%s', medicine='%s', action=%s, quantity=%d",
        pharmacy.pharmacy_name, item.medicine.medicine_name, action, item.quantity
    )
    return item


# Item 22: upload a stock file (CSV).
CSV_COLUMNS = ['medicine_name', 'strength', 'quantity', 'price']
MAX_CSV_ROWS = 1000
MAX_QUANTITY = 1000000
MAX_PRICE = Decimal('999999.99')  # Inventory.price has max_digits=8, decimal_places=2


def _stockable_medicines() -> Dict[str, List[Medicine]]:
    """All active, non-Schedule-X medicines grouped by lower-case name (one query)."""
    by_name: Dict[str, List[Medicine]] = {}
    medicines = Medicine.objects.filter(is_active=True).exclude(schedule=Medicine.SCHEDULE_X)
    for med in medicines:
        by_name.setdefault(med.medicine_name.strip().lower(), []).append(med)
    return by_name


def _find_medicine(by_name, name: str, strength: str) -> Tuple[Optional[Medicine], str]:
    """Returns (medicine, '') or (None, problem)."""
    matches = by_name.get(name.lower(), [])
    if strength:
        matches = [m for m in matches if m.strength.strip().lower() == strength.lower()]
    if not matches:
        label = f"{name} {strength}".strip()
        return None, f"'{label}' is not in the MediFind catalogue (ask the administrator to add it)"
    if len(matches) > 1:
        return None, f"'{name}' matches several catalogue medicines; fill in the strength column"
    return matches[0], ''


def _parse_quantity(text: str) -> Tuple[Optional[int], str]:
    try:
        qty = int(text)
    except ValueError:
        return None, f"quantity '{text}' is not a whole number"
    if qty < 0:
        return None, "quantity cannot be negative"
    if qty > MAX_QUANTITY:
        return None, "quantity is too large"
    return qty, ''


def _parse_price(text: str) -> Tuple[Optional[Decimal], str]:
    if text == '':
        return None, ''
    try:
        price = Decimal(text)
    except InvalidOperation:
        return None, f"price '{text}' is not a number"
    if not price.is_finite() or price < 0:
        return None, "price must be 0 or more"
    if price > MAX_PRICE:
        return None, "price is too large"
    if price != price.quantize(Decimal('0.01')):
        return None, "price can have at most 2 decimals"
    return price, ''


def import_stock_csv(pharmacy: Pharmacy, uploaded_file) -> Tuple[int, int, List[str]]:
    """
    Item 22: reads a CSV (medicine_name,strength,quantity,price) and sets the stock.
    ALL-OR-NOTHING: if any row has a problem nothing is imported.
    Returns (created, updated, errors); errors is a list of "Row N: problem".
    Row numbers are spreadsheet rows (the header is row 1).
    """
    text = io.TextIOWrapper(uploaded_file.file, encoding='utf-8-sig')
    try:
        reader = csv.DictReader(text)
        if not reader.fieldnames:
            return 0, 0, ["The file is empty."]
        reader.fieldnames = [(h or '').strip().lower() for h in reader.fieldnames]
        if 'medicine_name' not in reader.fieldnames or 'quantity' not in reader.fieldnames:
            return 0, 0, ["The first line must be the header: " + ','.join(CSV_COLUMNS)]
        rows = []
        for row in reader:
            rows.append(row)
            if len(rows) > MAX_CSV_ROWS:
                return 0, 0, [f"The file has more than {MAX_CSV_ROWS} rows. Split it into smaller files."]
    except UnicodeDecodeError:
        return 0, 0, ["The file is not UTF-8 text. In Excel use 'Save as > CSV UTF-8'."]
    except csv.Error as exc:
        return 0, 0, [f"The file could not be read as CSV ({exc})."]
    finally:
        text.detach()  # do not close the uploaded file

    if not rows:
        return 0, 0, ["The file has a header but no rows."]

    by_name = _stockable_medicines()
    errors: List[str] = []
    valid_rows = []
    seen_ids = set()
    for row_number, row in enumerate(rows, start=2):
        name = (row.get('medicine_name') or '').strip()
        strength = (row.get('strength') or '').strip()
        if not name:
            errors.append(f"Row {row_number}: medicine_name is empty")
            continue
        medicine, problem = _find_medicine(by_name, name, strength)
        if not problem and medicine.pk in seen_ids:
            problem = f"'{name}' appears more than once in the file"
        quantity, qty_problem = _parse_quantity((row.get('quantity') or '').strip())
        price, price_problem = _parse_price((row.get('price') or '').strip())
        problems = [p for p in (problem, qty_problem, price_problem) if p]
        if problems:
            errors.append(f"Row {row_number}: " + '; '.join(problems))
            continue
        seen_ids.add(medicine.pk)
        valid_rows.append((medicine, quantity, price))

    if errors:
        return 0, 0, errors

    created = updated = 0
    with transaction.atomic():
        for medicine, quantity, price in valid_rows:
            _, was_created = add_or_update_inventory(pharmacy, medicine, quantity, price)
            if was_created:
                created += 1
            else:
                updated += 1
    logger.info(
        "Stock CSV imported: pharmacy='%s', created=%d, updated=%d",
        pharmacy.pharmacy_name, created, updated
    )
    return created, updated, []


def sample_csv_rows() -> List[List[str]]:
    """Item 22: two example rows from the catalogue for the sample file."""
    wanted = [('Dolo 650', '650mg', '25', '32.00'), ('Electral ORS Powder', '21.8g sachet', '40', '22.00')]
    rows = []
    for name, strength, qty, price in wanted:
        med = Medicine.objects.filter(
            medicine_name__iexact=name, strength__iexact=strength, is_active=True
        ).exclude(schedule=Medicine.SCHEDULE_X).first()
        if med:
            rows.append([med.medicine_name, med.strength, qty, price])
    if not rows:  # catalogue without the demo medicines: use any two
        for med in Medicine.objects.filter(is_active=True).exclude(schedule=Medicine.SCHEDULE_X)[:2]:
            rows.append([med.medicine_name, med.strength, '10', ''])
    return rows


# ---------------------------------------------------------------------------
# v3 features 6 and 7: owner alerts (below minimum, expired, expiring soon)
# ---------------------------------------------------------------------------

def get_stock_alerts(pharmacy: Pharmacy, limit: int = 10) -> Dict[str, Any]:
    """Rows below the owner's minimum, expired rows and rows expiring within 30 days."""
    import datetime
    from django.db.models import F
    from django.utils import timezone
    from .models import EXPIRY_WARNING_DAYS
    today = timezone.localdate()
    rows = Inventory.objects.filter(pharmacy=pharmacy).select_related('medicine')
    below = rows.filter(min_quantity__isnull=False, quantity__lt=F('min_quantity')).order_by('quantity', 'medicine__medicine_name')
    expired = rows.filter(expiry_date__lt=today).order_by('expiry_date')
    soon = rows.filter(
        expiry_date__gte=today, expiry_date__lte=today + datetime.timedelta(days=EXPIRY_WARNING_DAYS)
    ).order_by('expiry_date')
    return {
        'below_minimum': list(below[:limit]),
        'below_minimum_count': below.count(),
        'expired': list(expired[:limit]),
        'expired_count': expired.count(),
        'expiring_soon': list(soon[:limit]),
        'expiring_soon_count': soon.count(),
    }


# ---------------------------------------------------------------------------
# v3 feature 5: "Report wrong stock"
# ---------------------------------------------------------------------------

def report_wrong_stock(customer, inventory: Inventory, reason: str, note: str = ''):
    """
    Saves a report and tells the pharmacy owner (in-app). One open report per customer
    per stock row per day. Raises ValidationError with a user-safe message.
    """
    import datetime
    from django.core.exceptions import ValidationError
    from django.utils import timezone
    from requests_app.models import Notification
    from .models import StockReport
    since = timezone.now() - datetime.timedelta(days=1)
    with transaction.atomic():
        if StockReport.objects.filter(
            reporter=customer, inventory=inventory, is_resolved=False, created_at__gte=since
        ).exists():
            raise ValidationError("You already reported this stock today. Thank you, the team will check it.")
        report = StockReport.objects.create(
            inventory=inventory, reporter=customer, reason=reason, note=note.strip()[:StockReport.MAX_NOTE_LENGTH]
        )
        Notification.objects.create(
            user=inventory.pharmacy.owner,
            message=(
                f"A customer reported the stock of '{inventory.medicine.medicine_name}' as wrong "
                f"({report.get_reason_display()}). Please check and update it."
            ),
        )
    logger.info("Stock report #%d: pharmacy='%s', medicine='%s', reason=%s",
                report.pk, inventory.pharmacy.pharmacy_name, inventory.medicine.medicine_name, reason)
    return report


def resolve_stock_report(report_id: int, admin_user):
    """v3 feature 5: the admin marks a report as checked."""
    from django.utils import timezone
    from .models import StockReport
    updated = StockReport.objects.filter(pk=report_id, is_resolved=False).update(
        is_resolved=True, resolved_by=admin_user, resolved_at=timezone.now()
    )
    return updated > 0
