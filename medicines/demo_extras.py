"""
v3 demo data for the new fields: home delivery (shops), minimum stock and expiry date (stock rows).

Used by `seed_data` (fresh local databases) and by the `fill_demo_extras` command (the live
database, from build.sh when DEMO_SEED=True). It is safe to run any number of times:

- it only touches the demo shops (see demo_shops()) and their stock rows;
- it only fills a field that is still empty (NULL), with a conditional UPDATE, so a value an owner
  has set (or cleared and set again) is never overwritten. Only `seed_data` asks for refresh=True,
  which also replaces old values, so that the expiry dates look recent again;
- it never deletes anything and never changes quantities, prices or "updated" times
  (queryset.update() skips Inventory.save(), so freshness badges and alerts are untouched);
- the values are deterministic (seeded by the row id), so a re-run gives the same result.
"""
import datetime
import random
from typing import Dict

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from inventory.models import Inventory
from pharmacies.models import Pharmacy

# The safe mark of a demo shop: this registration number AND this owner account. A shop owner can
# change neither of them (the name can be edited, and a real shop could be called "[DEMO] ...").
DEMO_OWNER_BY_REG_NO = {
    'DEMO-AP-BPT-101': 'clocktower_owner',
    'DEMO-AP-BPT-102': 'srilakshmi_owner',
    'DEMO-AP-CRL-103': 'venkateswara_owner',
    'DEMO-AP-CRL-104': 'churchroad_owner',
    'DEMO-AP-KLP-105': 'karlapalem_owner',
    'DEMO-AP-PNR-106': 'ponnurhealth_owner',
    'DEMO-AP-BPT-107': 'patelnagar_owner',
    'DEMO-AP-BPT-108': 'busstand_owner',
    'DEMO-AP-BPT-109': 'srinivasanagar_owner',
    'DEMO-AP-BPT-110': 'collegeroad_owner',
    'DEMO-AP-CRL-111': 'kothapeta_owner',
    'DEMO-AP-VTP-112': 'vetapalemmarket_owner',
    'DEMO-AP-VTP-113': 'sairam_owner',
    'DEMO-AP-PNR-114': 'itikampadu_owner',
    'DEMO-AP-RPL-115': 'repalletown_owner',
    'DEMO-AP-RPL-116': 'azadstreet_owner',
    'DEMO-AP-NZP-117': 'harbourroad_owner',
    'DEMO-AP-SRL-118': 'beachroad_owner',
    'DEMO-AP-PTV-119': 'pittalavanipalem_owner',
    'DEMO-AP-PCR-120': 'parchurmain_owner',
    'DEMO-AP-PCR-121': 'annapurna_owner',
    'DEMO-AP-RPL-122': 'mayabazar_owner',
}


def demo_shops():
    """The made-up shops from seed_data, also when they were renamed or revoked."""
    mark = Q()
    for reg_no, username in DEMO_OWNER_BY_REG_NO.items():
        mark |= Q(registration_number=reg_no, owner__username=username)
    return Pharmacy.objects.filter(mark)


# 12 of the 20 approved demo shops deliver (registration number -> radius in km).
# Village shops (Karlapalem, Nizampatnam, Suryalanka, ...) do not, which is realistic.
DELIVERY_RADIUS_BY_REG_NO = {
    'DEMO-AP-BPT-101': 5,  # Clock Tower Medicals, Bapatla
    'DEMO-AP-BPT-102': 3,  # Sri Lakshmi Medical Hall, Bapatla
    'DEMO-AP-CRL-103': 5,  # Venkateswara Medical Stores, Chirala
    'DEMO-AP-CRL-104': 4,  # Church Road Chemists, Chirala
    'DEMO-AP-PNR-106': 6,  # Ponnur Health Pharmacy
    'DEMO-AP-BPT-108': 3,  # Bus Stand Medicals, Bapatla
    'DEMO-AP-BPT-109': 4,  # Srinivasa Nagar Pharmacy, Bapatla
    'DEMO-AP-BPT-110': 3,  # College Road Medical Hall, Bapatla
    'DEMO-AP-CRL-111': 5,  # Kothapeta Medicals, Chirala
    'DEMO-AP-RPL-115': 8,  # Repalle Town Pharmacy
    'DEMO-AP-RPL-116': 4,  # Azad Street Medicals, Repalle
    'DEMO-AP-PCR-120': 6,  # Parchur Main Road Pharmacy
}

# The shop whose owner login is used in the demo: it always gets one expired row,
# two rows expiring soon and two rows below the minimum, so the dashboard has something to show.
SHOWCASE_REG_NO = 'DEMO-AP-BPT-101'

# Medicines used by the demo stories, the demo script, the docs and the browser tests.
# They never get an expired date (that would hide them from customers).
PROTECTED_MEDICINES = {
    'Dolo 650', 'Calpol 650', 'Pacimol 650', 'Lantus Solostar', 'Levoflox 500', 'Vertin 16',
    'Istavel 100', 'Pan 40', 'Telma 40', 'Crocin Advance 500', 'Glycomet 500', 'Electral ORS Powder',
    'Cetzine 10mg', 'Asthalin Inhaler',
}

EXPIRED_SHARE = 0.03       # about 3% of other rows are expired (hidden from customers)
EXPIRING_SOON_SHARE = 0.06  # about 6% expire within 30 days
MIN_QUANTITY_SHARE = 0.35   # about a third of rows get a minimum


def _set_if_empty(model, pk, field, value) -> int:
    """Conditional UPDATE: writes `value` only while the field is still NULL. Returns 0 or 1."""
    return model.objects.filter(pk=pk, **{f'{field}__isnull': True}).update(**{field: value})


def _planned_row_values(row, today, rng):
    """(min_quantity, expiry_date) for an ordinary demo row."""
    min_quantity = rng.choice([5, 10, 15, 20]) if rng.random() < MIN_QUANTITY_SHARE else None
    roll = rng.random()
    if roll < EXPIRED_SHARE and row.medicine.medicine_name not in PROTECTED_MEDICINES:
        expiry = today - datetime.timedelta(days=rng.randint(3, 60))
    elif roll < EXPIRED_SHARE + EXPIRING_SOON_SHARE:
        expiry = today + datetime.timedelta(days=rng.randint(5, 29))
    else:
        expiry = today + datetime.timedelta(days=rng.randint(90, 720))
    return min_quantity, expiry


def _showcase_values(rows, today) -> Dict[int, tuple]:
    """Fixed examples for the showcase shop: 1 expired, 2 expiring soon, 2 below minimum."""
    candidates = [r for r in rows if r.medicine.medicine_name not in PROTECTED_MEDICINES]
    candidates.sort(key=lambda r: r.medicine.medicine_name)
    plan = {}
    if candidates:
        plan[candidates[0].pk] = (None, today - datetime.timedelta(days=10))
    for row, days in zip(candidates[1:3], (12, 25)):
        plan[row.pk] = (None, today + datetime.timedelta(days=days))
    for row in candidates[3:5]:
        plan[row.pk] = (row.quantity + 5, today + datetime.timedelta(days=365))
    return plan


def demo_extras_state() -> Dict[str, int]:
    """
    What the [DEMO] shops have NOW (filled earlier or just now). The build log prints it next to
    the "filled" counts, so a re-deploy that fills nothing (all values already set) is not mistaken
    for a failed fill.
    """
    today = timezone.localdate()
    shops = demo_shops()
    rows = Inventory.objects.filter(pharmacy__in=shops)
    return {
        'delivering_shops': shops.filter(delivers=True, delivery_radius_km__isnull=False).count(),
        'with_expiry': rows.filter(expiry_date__isnull=False).count(),
        'expired': rows.filter(expiry_date__lt=today).count(),
        'expiring_soon': rows.filter(expiry_date__gte=today,
                                     expiry_date__lte=today + datetime.timedelta(days=30)).count(),
        'with_minimum': rows.filter(min_quantity__isnull=False).count(),
    }


def describe_state(state: Dict[str, int]) -> str:
    return (f"{state['delivering_shops']} [DEMO] shops deliver, {state['with_expiry']} stock rows have an "
            f"expiry date ({state['expired']} expired, {state['expiring_soon']} expiring within 30 days), "
            f"{state['with_minimum']} have a minimum stock value")


def fill_demo_extras(dry_run: bool = False, refresh: bool = False) -> Dict[str, int]:
    """
    Fills the v3 demo fields; with refresh=True first empties them, so every value is set again. Returns counts of what was (or, with dry_run, would be) filled.
    """
    today = timezone.localdate()
    counts = {'demo_shops': 0, 'shops_delivery': 0, 'stock_rows': 0, 'min_quantity': 0,
              'expiry_date': 0, 'expired': 0, 'expiring_soon': 0}
    shops = list(demo_shops().order_by('pk'))
    counts['demo_shops'] = len(shops)

    with transaction.atomic():
        if refresh and not dry_run:
            demo_shops().update(delivers=False, delivery_radius_km=None)
            Inventory.objects.filter(pharmacy__in=shops).update(min_quantity=None, expiry_date=None)
            shops = list(demo_shops().order_by('pk'))
        for shop in shops:
            radius = DELIVERY_RADIUS_BY_REG_NO.get(shop.registration_number)
            if radius and shop.delivery_radius_km is None:
                counts['shops_delivery'] += 1
                if not dry_run:
                    Pharmacy.objects.filter(pk=shop.pk, delivery_radius_km__isnull=True).update(
                        delivers=True, delivery_radius_km=radius
                    )

            rows = list(Inventory.objects.filter(pharmacy=shop).select_related('medicine').order_by('pk'))
            counts['stock_rows'] += len(rows)
            showcase = _showcase_values(rows, today) if shop.registration_number == SHOWCASE_REG_NO else {}
            for row in rows:
                if row.pk in showcase:
                    min_quantity, expiry = showcase[row.pk]
                else:
                    min_quantity, expiry = _planned_row_values(row, today, random.Random(f'v3-{row.pk}'))
                if min_quantity is not None and row.min_quantity is None:
                    counts['min_quantity'] += 1 if dry_run else _set_if_empty(Inventory, row.pk, 'min_quantity', min_quantity)
                if row.expiry_date is None:
                    filled = 1 if dry_run else _set_if_empty(Inventory, row.pk, 'expiry_date', expiry)
                    counts['expiry_date'] += filled
                    if filled and expiry < today:
                        counts['expired'] += 1
                    elif filled and expiry <= today + datetime.timedelta(days=30):
                        counts['expiring_soon'] += 1
    return counts
