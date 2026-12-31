import os
import random

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand, CommandError
from datetime import time, timedelta

from django.db import transaction
from django.utils import timezone
from inventory.models import Inventory
from medicines.demo_extras import (
    DEMO_OWNER_BY_REG_NO, demo_extras_state, demo_shops, describe_state, fill_demo_extras,
)
from medicines.models import Medicine, SearchLog
from pharmacies.models import Pharmacy, PharmacyApprovalLog
from requests_app.models import AvailabilityRequest, Notification

User = get_user_model()

# The safe mark of a demo account. Users can edit their name and email, but not their groups.
DEMO_GROUP = 'Demo data (seed_data)'


def demo_user(group, username, email, password, **details):
    """
    Creates a demo account or gives it back its details and password. An existing account counts
    as a demo account only if it is in the demo group, or (accounts from before the group existed)
    still has the demo email. Anything else may be a real person: stop, change nothing.
    """
    user = User.objects.filter(username=username).first()
    if user is None:
        user = User(username=username)
    elif user.email != email and not user.groups.filter(pk=group.pk).exists():
        raise CommandError(
            f"The account '{username}' exists, but it is not marked as a demo account and its email is not "
            f"{email}. It may belong to a real person, so nothing was changed. In Django admin, rename the "
            f"account, or (if it is the demo account) set its email back to {email}, and run this again."
        )
    for field, value in {'email': email, 'is_active': True, **details}.items():
        setattr(user, field, value)
    user.set_password(password)
    user.save()
    user.groups.add(group)
    return user


def restore_demo_shop(owner, spec):
    """Creates a demo shop or gives it back its name, details and approval state."""
    reg_no = spec['reg_no']
    if DEMO_OWNER_BY_REG_NO.get(reg_no) != owner.username:
        raise CommandError(f"{reg_no} / {owner.username} is missing in medicines/demo_extras.py.")
    shop = Pharmacy.objects.filter(registration_number=reg_no).first()
    if shop is None:
        if Pharmacy.objects.filter(owner=owner).exists():
            raise CommandError(f"The demo owner '{owner.username}' has a shop without the number {reg_no}. "
                               f"Nothing was changed. Set the number back in Django admin and run this again.")
        shop = Pharmacy(owner=owner, registration_number=reg_no)
    elif shop.owner_id != owner.pk:
        raise CommandError(f"The shop with the number {reg_no} does not belong to '{owner.username}'. It may be "
                           f"a real shop, so nothing was changed. Correct it in Django admin and run this again.")
    old_status = shop.approval_status if shop.pk else None
    shop.pharmacy_name = spec['name']
    shop.address = spec['address']
    shop.city = spec['city']
    shop.state = 'Andhra Pradesh'
    shop.pincode = spec['pincode']
    shop.phone_number = spec['phone']
    shop.latitude, shop.longitude = spec['lat'], spec['lng']
    shop.opens_at, shop.closes_at = spec['hours']
    shop.closed_on = None
    shop.approval_status = Pharmacy.STATUS_APPROVED if spec['approved'] else Pharmacy.STATUS_PENDING
    shop.save()
    if old_status and old_status != shop.approval_status:
        PharmacyApprovalLog.objects.create(pharmacy=shop, from_status=old_status, to_status=shop.approval_status,
                                           reason="Demo data was refreshed")
    return shop


def restore_demo_stock(stock_patterns, mrp, now):
    """
    Sets quantity and price of the planned stock rows and makes all rows of the demo shops look recent.
    Written without Inventory.save(), which would send back-in-stock alerts to real customers.
    """
    planned = {(shop.pk, med.pk): qty for shop, items in stock_patterns for med, qty in items}
    rows = {(row.pharmacy_id, row.medicine_id): row
            for row in Inventory.objects.filter(pharmacy__in=demo_shops())}
    new_rows = []
    for (shop_id, med_id), qty in planned.items():
        row = rows.get((shop_id, med_id))
        if row is None:
            row = Inventory(pharmacy_id=shop_id, medicine_id=med_id)
            new_rows.append(row)
        row.quantity, row.price = qty, mrp[med_id]
        row.availability_status = 'IN_STOCK' if qty > 10 else 'LOW_STOCK' if qty > 0 else 'OUT_OF_STOCK'
    for row in rows.values():
        row.updated_at = now
    Inventory.objects.bulk_update(rows.values(), ['quantity', 'price', 'availability_status', 'updated_at'],
                                  batch_size=200)
    Inventory.objects.bulk_create(new_rows)


def restore_demo_requests(sample_requests, now):
    """
    Finds each example request by demo customer, demo shop, medicine and its exact text (the oldest one,
    never one with a photo or a home delivery), resets it and makes it recent.
    """
    for i, spec in enumerate(sample_requests):
        req = AvailabilityRequest.objects.filter(
            customer=spec['customer'], pharmacy=spec['pharmacy'], medicine=spec['medicine'],
            request_message=spec['msg'], quantity_requested=spec['qty'], is_delivery=False, prescription__isnull=True,
        ).order_by('pk').first()
        if req is None:
            req = AvailabilityRequest.objects.create(
                customer=spec['customer'], pharmacy=spec['pharmacy'], medicine=spec['medicine'],
                request_message=spec['msg'], quantity_requested=spec['qty'])
        when = now - timedelta(minutes=len(sample_requests) - i)
        AvailabilityRequest.objects.filter(pk=req.pk).update(
            status=spec['status'], available_quantity=spec.get('available'),
            cancel_reason=spec.get('cancel_reason', ''), pharmacy_response=spec['resp'],
            created_at=when, updated_at=when)


def restore_demo_notification(user, message, now):
    """`user` is always a demo account. Creates the example notification or makes it recent and unread."""
    note = Notification.objects.filter(user=user, message=message).order_by('pk').first()
    if note is None:
        note = Notification.objects.create(user=user, message=message)
    Notification.objects.filter(pk=note.pk).update(created_at=now, is_read=False)


def restore_demo_searches(example_searches, now):
    """Real searches have is_demo=False and are never touched."""
    if not SearchLog.objects.filter(is_demo=True).exists():
        # Databases from before the mark: the first version wrote these searches only into an empty
        # table, in this order. Mark them only if the oldest rows are exactly those, written at once.
        oldest = list(SearchLog.objects.order_by('pk')[:len(example_searches)])
        if ([(s.query, s.city, s.in_stock_results) for s in oldest] == example_searches
                and max(s.created_at for s in oldest) - min(s.created_at for s in oldest) < timedelta(minutes=1)):
            SearchLog.objects.filter(pk__in=[s.pk for s in oldest]).update(is_demo=True)
    for query, city, found in example_searches:
        SearchLog.objects.get_or_create(
            query=query, city=city, is_demo=True, defaults={'in_stock_results': found})
    SearchLog.objects.filter(is_demo=True).update(created_at=now)


class Command(BaseCommand):
    help = (
        "Creates the MediFind demo data, or refreshes it: demo shops and accounts get their details back, "
        "and stock, expiry dates, example requests and searches look recent again. Real shops, users, "
        "requests and searches are never changed. All or nothing (one transaction)."
    )

    def handle(self, *args, **options):
        # Review known #2: this command creates/resets admin/admin123, so it
        # must never run against a production (DEBUG=False) database.
        # Item 8: the online demo (DEBUG=False) may be seeded only on purpose, with
        # DEMO_SEED=True and a strong admin password from DEMO_ADMIN_PASSWORD.
        admin_password = 'admin123'
        if not settings.DEBUG:
            if os.environ.get('DEMO_SEED', '').strip().lower() != 'true':
                raise CommandError(
                    "seed_data refuses to run when DEBUG is False. It creates the demo "
                    "superuser admin/admin123. Run it only locally with DEBUG=True, or set "
                    "DEMO_SEED=True and DEMO_ADMIN_PASSWORD for an online demo."
                )
            admin_password = os.environ.get('DEMO_ADMIN_PASSWORD', '')
            if len(admin_password) < 12:
                raise CommandError("DEMO_SEED=True needs DEMO_ADMIN_PASSWORD with at least 12 characters.")
        self.stdout.write(self.style.WARNING("Starting MediFind sample data population..."))

        with transaction.atomic():
            # 1. Admin Account
            admin_user, created = User.objects.get_or_create(
                username='admin',
                defaults={
                    'email': 'admin@medifind.test',
                    'role': 'ADMIN',
                    'phone_number': '+91 9900011100',
                    'is_staff': True,
                    'is_superuser': True,
                }
            )
            if not admin_user.is_superuser:
                raise CommandError("The account 'admin' exists but is not an administrator, so it may belong to a "
                                   "real person. Nothing was changed. Rename it in Django admin and run this again.")
            admin_user.set_password(admin_password)
            admin_user.save()
            self.stdout.write(self.style.SUCCESS("[OK] Admin user created: admin" + (" / admin123" if settings.DEBUG else "")))

            now = timezone.now()
            demo_group, _ = Group.objects.get_or_create(name=DEMO_GROUP)

            # 2. Customer Accounts (items 4: Telugu names, local mobile numbers)
            customers_data = [
                ('customer1', 'customer1@medifind.test', '+91 9849011111', 'Ravi', 'Teja'),
                ('customer2', 'customer2@medifind.test', '+91 9849022222', 'Lakshmi', 'Prasanna'),
                ('customer3', 'customer3@medifind.test', '+91 9849033333', 'Srinivasa', 'Rao'),
            ]
            customers = []
            for username, email, phone, first, last in customers_data:
                customers.append(demo_user(demo_group, username, email, 'password123', role='CUSTOMER',
                                           phone_number=phone, first_name=first, last_name=last))
            self.stdout.write(self.style.SUCCESS(f"[OK] {len(customers)} Customer accounts created (password: password123)"))

            # 3. Pharmacy Owners & Pharmacies (items 1-4): 20 approved + 2 pending across Bapatla
            # district (Bapatla, Chirala, Vetapalem, Karlapalem, Ponnur, Repalle, Nizampatnam,
            # Suryalanka, Pittalavanipalem, Parchur). Names are made up and marked [DEMO]. Each shop sits
            # on a real street; coordinates are points of that street in OpenStreetMap (way id).
            pharmacies_specs = [
                {
                    'owner_username': 'clocktower_owner',
                    'email': 'clocktower@medifind.test',
                    'phone': '+91 9440100001',
                    'name': '[DEMO] Clock Tower Medicals',
                    'reg_no': 'DEMO-AP-BPT-101',
                    'address': 'Railway Station Main Road, near Railway Station',  # OSM way 396477722
                    'city': 'Bapatla',
                    'pincode': '522101',
                    'lat': 15.905554,
                    'lng': 80.468750,
                    'hours': (time(8, 0), time(22, 0)),
                    'approved': True,
                },
                {
                    'owner_username': 'srilakshmi_owner',
                    'email': 'srilakshmi@medifind.test',
                    'phone': '+91 9440100002',
                    'name': '[DEMO] Sri Lakshmi Medical Hall',
                    'reg_no': 'DEMO-AP-BPT-102',
                    'address': 'Rail Peta Road',  # OSM way 621945477
                    'city': 'Bapatla',
                    'pincode': '522101',
                    'lat': 15.909647,
                    'lng': 80.468179,
                    'hours': (time(0, 0), time(0, 0)),  # open 24 hours
                    'approved': True,
                },
                {
                    'owner_username': 'venkateswara_owner',
                    'email': 'venkateswara@medifind.test',
                    'phone': '+91 9440100003',
                    'name': '[DEMO] Venkateswara Medical Stores',
                    'reg_no': 'DEMO-AP-CRL-103',
                    'address': 'Station Road',  # OSM way 263595093
                    'city': 'Chirala',
                    'pincode': '523155',
                    'lat': 15.829451,
                    'lng': 80.352704,
                    'hours': (time(7, 30), time(21, 30)),
                    'approved': True,
                },
                {
                    'owner_username': 'churchroad_owner',
                    'email': 'churchroad@medifind.test',
                    'phone': '+91 9440100004',
                    'name': '[DEMO] Church Road Chemists',
                    'reg_no': 'DEMO-AP-CRL-104',
                    'address': 'Church Road',  # OSM way 244466153
                    'city': 'Chirala',
                    'pincode': '523155',
                    'lat': 15.827137,
                    'lng': 80.357373,
                    'hours': (time(9, 0), time(21, 0)),
                    'approved': True,
                },
                {
                    'owner_username': 'karlapalem_owner',
                    'email': 'karlapalem@medifind.test',
                    'phone': '+91 9440100005',
                    'name': '[DEMO] Karlapalem Village Medicals',
                    'reg_no': 'DEMO-AP-KLP-105',
                    'address': 'National Highway 216, Main Bazaar',  # OSM way 1066627968
                    'city': 'Karlapalem',
                    'pincode': '522111',
                    'lat': 15.945579,
                    'lng': 80.548214,
                    'hours': (time(8, 0), time(20, 0)),
                    'approved': True,
                },
                {
                    'owner_username': 'ponnurhealth_owner',
                    'email': 'ponnurhealth@medifind.test',
                    'phone': '+91 9440100006',
                    'name': '[DEMO] Ponnur Health Pharmacy',
                    'reg_no': 'DEMO-AP-PNR-106',
                    'address': 'Ponnur - Repalle Road',  # OSM way 260441553
                    'city': 'Ponnur',
                    'pincode': '522124',
                    'lat': 16.066154,
                    'lng': 80.551703,
                    'hours': (time(8, 30), time(23, 0)),
                    'approved': True,
                },
                {
                    'owner_username': 'patelnagar_owner',
                    'email': 'patelnagar@medifind.test',
                    'phone': '+91 9440100007',
                    'name': '[DEMO] Patel Nagar Pharmacy',
                    'reg_no': 'DEMO-AP-BPT-107',
                    'address': 'Patel Nagar 1st Line',  # OSM way 1119817501
                    'city': 'Bapatla',
                    'pincode': '522101',
                    'lat': 15.903954,
                    'lng': 80.478376,
                    'hours': (time(9, 0), time(21, 0)),
                    'approved': False,  # For testing admin approval flow
                },
                # More shops across Bapatla district (demo-data expansion). Coordinates are
                # points of the named street in OpenStreetMap (way id). Suryalanka has no PIN
                # in OpenStreetMap; it uses Bapatla's 522101.
                {
                    'owner_username': 'busstand_owner',
                    'email': 'busstand@medifind.test',
                    'phone': '+91 9440100008',
                    'name': '[DEMO] Bus Stand Medicals',
                    'reg_no': 'DEMO-AP-BPT-108',
                    'address': 'Guntur - Chirala Road, near RTC Bus Stand',  # OSM way 22831967
                    'city': 'Bapatla',
                    'pincode': '522101',
                    'lat': 15.908246,
                    'lng': 80.479067,
                    'hours': (time(6, 0), time(23, 0)),
                    'approved': True,
                },
                {
                    'owner_username': 'srinivasanagar_owner',
                    'email': 'srinivasanagar@medifind.test',
                    'phone': '+91 9440100009',
                    'name': '[DEMO] Srinivasa Nagar Pharmacy',
                    'reg_no': 'DEMO-AP-BPT-109',
                    'address': 'Srinivasa Nagar 1st Line',  # OSM way 1119817449
                    'city': 'Bapatla',
                    'pincode': '522101',
                    'lat': 15.906431,
                    'lng': 80.482856,
                    'hours': (time(9, 0), time(21, 0)),
                    'approved': True,
                },
                {
                    'owner_username': 'collegeroad_owner',
                    'email': 'collegeroad@medifind.test',
                    'phone': '+91 9440100010',
                    'name': '[DEMO] College Road Medical Hall',
                    'reg_no': 'DEMO-AP-BPT-110',
                    'address': 'Agricultural College Main Road',  # OSM way 678586776
                    'city': 'Bapatla',
                    'pincode': '522101',
                    'lat': 15.899979,
                    'lng': 80.470086,
                    'hours': (time(8, 0), time(20, 30)),
                    'approved': True,
                },
                {
                    'owner_username': 'kothapeta_owner',
                    'email': 'kothapeta@medifind.test',
                    'phone': '+91 9440100011',
                    'name': '[DEMO] Kothapeta Medicals',
                    'reg_no': 'DEMO-AP-CRL-111',
                    'address': 'Kothapeta Main Road',  # OSM way 901376784
                    'city': 'Chirala',
                    'pincode': '523155',
                    'lat': 15.823138,
                    'lng': 80.362466,
                    'hours': (time(0, 0), time(0, 0)),  # open 24 hours
                    'approved': True,
                },
                {
                    'owner_username': 'vetapalemmarket_owner',
                    'email': 'vetapalemmarket@medifind.test',
                    'phone': '+91 9440100012',
                    'name': '[DEMO] Vetapalem Market Medicals',
                    'reg_no': 'DEMO-AP-VTP-112',
                    'address': 'Market Road',  # OSM way 197939503
                    'city': 'Vetapalem',
                    'pincode': '523187',
                    'lat': 15.779281,
                    'lng': 80.308657,
                    'hours': (time(8, 0), time(21, 0)),
                    'approved': True,
                },
                {
                    'owner_username': 'sairam_owner',
                    'email': 'sairam@medifind.test',
                    'phone': '+91 9440100013',
                    'name': '[DEMO] Sai Ram Medical Stores',
                    'reg_no': 'DEMO-AP-VTP-113',
                    'address': 'Ravuru Road',  # OSM way 206863411
                    'city': 'Vetapalem',
                    'pincode': '523187',
                    'lat': 15.785251,
                    'lng': 80.306977,
                    'hours': (time(7, 0), time(13, 0)),  # closes early
                    'approved': True,
                },
                {
                    'owner_username': 'itikampadu_owner',
                    'email': 'itikampadu@medifind.test',
                    'phone': '+91 9440100014',
                    'name': '[DEMO] Itikampadu Road Medicals',
                    'reg_no': 'DEMO-AP-PNR-114',
                    'address': 'Itikampadu Main Road',  # OSM way 846355366
                    'city': 'Ponnur',
                    'pincode': '522124',
                    'lat': 16.069184,
                    'lng': 80.541826,
                    'hours': (time(11, 0), time(22, 0)),  # opens late
                    'approved': True,
                },
                {
                    'owner_username': 'repalletown_owner',
                    'email': 'repalletown@medifind.test',
                    'phone': '+91 9440100015',
                    'name': '[DEMO] Repalle Town Pharmacy',
                    'reg_no': 'DEMO-AP-RPL-115',
                    'address': 'Municipal Office Road',  # OSM way 22832014
                    'city': 'Repalle',
                    'pincode': '522265',
                    'lat': 16.017446,
                    'lng': 80.824940,
                    'hours': (time(8, 0), time(22, 30)),
                    'approved': True,
                },
                {
                    'owner_username': 'azadstreet_owner',
                    'email': 'azadstreet@medifind.test',
                    'phone': '+91 9440100016',
                    'name': '[DEMO] Azad Street Medicals',
                    'reg_no': 'DEMO-AP-RPL-116',
                    'address': 'Azad Vari Street',  # OSM way 548343028
                    'city': 'Repalle',
                    'pincode': '522265',
                    'lat': 16.023086,
                    'lng': 80.835674,
                    'hours': (time(9, 0), time(19, 0)),
                    'approved': True,
                },
                {
                    'owner_username': 'harbourroad_owner',
                    'email': 'harbourroad@medifind.test',
                    'phone': '+91 9440100017',
                    'name': '[DEMO] Harbour Road Medicals',
                    'reg_no': 'DEMO-AP-NZP-117',
                    'address': 'Machavaram - Alluru - Nizampatnam Road',  # OSM way 680579180
                    'city': 'Nizampatnam',
                    'pincode': '522314',
                    'lat': 15.902032,
                    'lng': 80.662477,
                    'hours': (time(7, 0), time(19, 0)),
                    'approved': True,
                },
                {
                    'owner_username': 'beachroad_owner',
                    'email': 'beachroad@medifind.test',
                    'phone': '+91 9440100018',
                    'name': '[DEMO] Beach Road First Aid Pharmacy',
                    'reg_no': 'DEMO-AP-SRL-118',
                    'address': 'Bapatla - Suryalanka Road',  # OSM way 396477720
                    'city': 'Suryalanka',
                    'pincode': '522101',
                    'lat': 15.848392,
                    'lng': 80.504668,
                    'hours': (time(10, 0), time(18, 0)),
                    'approved': True,
                },
                {
                    'owner_username': 'pittalavanipalem_owner',
                    'email': 'pittalavanipalem@medifind.test',
                    'phone': '+91 9440100019',
                    'name': '[DEMO] Pittalavanipalem Medicals',
                    'reg_no': 'DEMO-AP-PTV-119',
                    'address': 'Repalle - Pittalavanipalem Road',  # OSM way 665299086
                    'city': 'Pittalavanipalem',
                    'pincode': '522329',
                    'lat': 15.980416,
                    'lng': 80.630599,
                    'hours': (time(8, 0), time(20, 0)),
                    'approved': True,
                },
                {
                    'owner_username': 'parchurmain_owner',
                    'email': 'parchurmain@medifind.test',
                    'phone': '+91 9440100020',
                    'name': '[DEMO] Parchur Main Road Pharmacy',
                    'reg_no': 'DEMO-AP-PCR-120',
                    'address': 'Parchuru Main Road',  # OSM way 1490494902
                    'city': 'Parchur',
                    'pincode': '523169',
                    'lat': 15.963471,
                    'lng': 80.278746,
                    'hours': (time(8, 0), time(21, 0)),
                    'approved': True,
                },
                {
                    'owner_username': 'annapurna_owner',
                    'email': 'annapurna@medifind.test',
                    'phone': '+91 9440100021',
                    'name': '[DEMO] Annapurna Medical Hall',
                    'reg_no': 'DEMO-AP-PCR-121',
                    'address': 'Bapatla - Paruchuru Road',  # OSM way 642788838
                    'city': 'Parchur',
                    'pincode': '523169',
                    'lat': 15.957182,
                    'lng': 80.281389,
                    'hours': (time(0, 0), time(0, 0)),  # open 24 hours
                    'approved': True,
                },
                {
                    'owner_username': 'mayabazar_owner',
                    'email': 'mayabazar@medifind.test',
                    'phone': '+91 9440100022',
                    'name': '[DEMO] Maya Bazar Pharmacy',
                    'reg_no': 'DEMO-AP-RPL-122',
                    'address': 'Maya Bazar',  # OSM way 548342844
                    'city': 'Repalle',
                    'pincode': '522265',
                    'lat': 16.025374,
                    'lng': 80.838730,
                    'hours': (time(9, 0), time(21, 0)),
                    'approved': False,  # second pending shop
                },
            ]

            pharmacies = []
            for spec in pharmacies_specs:
                owner = demo_user(demo_group, spec['owner_username'], spec['email'], 'password123',
                                  role='PHARMACY', phone_number=spec['phone'])
                pharmacies.append(restore_demo_shop(owner, spec))

            self.stdout.write(self.style.SUCCESS(f"[OK] {len(pharmacies)} Demo Pharmacies initialized."))

            # 4. Medicine catalogue. Schedule: OTC / H / H1 (demo classification, item 28).
            # MRP is an example price per strip/pack in rupees (item 5).
            medicines_catalog = [
                # Antibiotics
                ('Amoxicillin 500mg', 'Amoxicillin Trihydrate', '500mg', 'Capsule', 'Antibiotics', 'Broad-spectrum penicillin antibiotic used for bacterial infections.', 'H', 95),
                ('Azithromycin 500mg', 'Azithromycin Dihydrate', '500mg', 'Tablet', 'Antibiotics', 'Macrolide antibiotic for respiratory tract and skin infections.', 'H', 120),
                ('Ciprofloxacin 500mg', 'Ciprofloxacin Hydrochloride', '500mg', 'Tablet', 'Antibiotics', 'Fluoroquinolone antibiotic for urinary tract and systemic infections.', 'H', 45),
                ('Cefixime 200mg', 'Cefixime Trihydrate', '200mg', 'Tablet', 'Antibiotics', 'Third-generation cephalosporin antibiotic.', 'H1', 110),
                ('Doxycycline 100mg', 'Doxycycline Hyclate', '100mg', 'Capsule', 'Antibiotics', 'Tetracycline antibiotic used for acne and respiratory infections.', 'H', 60),
                ('Augmentin 625 Duo', 'Amoxicillin + Clavulanic Acid', '625mg', 'Tablet', 'Antibiotics', 'Penicillin antibiotic with beta-lactamase inhibitor.', 'H', 225),

                # Analgesics & Antipyretic
                ('Dolo 650', 'Paracetamol', '650mg', 'Tablet', 'Antipyretic', 'Fever reducer and mild-to-moderate analgesic.', 'OTC', 32),
                ('Crocin Advance 500', 'Paracetamol', '500mg', 'Tablet', 'Antipyretic', 'Fever and headache relief tablet.', 'OTC', 20),
                ('Combiflam', 'Ibuprofen + Paracetamol', '400mg/325mg', 'Tablet', 'Analgesics & Pain Relief', 'Anti-inflammatory and pain relief tablet.', 'OTC', 45),
                ('Brufen 400', 'Ibuprofen', '400mg', 'Tablet', 'Analgesics & Pain Relief', 'Non-steroidal anti-inflammatory drug (NSAID).', 'H', 25),
                ('Volini Gel', 'Diclofenac Diethylamine', '30g', 'Ointment', 'Analgesics & Pain Relief', 'Topical analgesic for musculoskeletal pain and sprains.', 'OTC', 140),
                ('Zerodol-SP', 'Aceclofenac + Paracetamol + Serratiopeptidase', '100mg/325mg/15mg', 'Tablet', 'Analgesics & Pain Relief', 'Pain and swelling relief formulation.', 'H', 130),

                # Antidiabetic
                ('Glycomet 500', 'Metformin Hydrochloride', '500mg', 'Tablet', 'Antidiabetic', 'Medication for Type 2 diabetes.', 'H', 35),
                ('Januvia 100mg', 'Sitagliptin Phosphate', '100mg', 'Tablet', 'Antidiabetic', 'DPP-4 inhibitor for glycemic control.', 'H', 450),
                ('Amaryl 2mg', 'Glimepiride', '2mg', 'Tablet', 'Antidiabetic', 'Sulfonylurea oral antidiabetic drug.', 'H', 190),
                ('Lantus Solostar', 'Insulin Glargine', '100 IU/ml (3ml)', 'Injection', 'Antidiabetic', 'Long-acting basal insulin pen.', 'H', 720),

                # Cardiovascular & Blood Pressure
                ('Telma 40', 'Telmisartan', '40mg', 'Tablet', 'Cardiovascular', 'Angiotensin II receptor antagonist for hypertension.', 'H', 230),
                ('Amlopres 5', 'Amlodipine Besylate', '5mg', 'Tablet', 'Cardiovascular', 'Calcium channel blocker for high blood pressure and angina.', 'H', 40),
                ('Atorva 10', 'Atorvastatin Calcium', '10mg', 'Tablet', 'Cardiovascular', 'Statin medication to lower LDL cholesterol.', 'H', 105),
                ('Ecosprin 75', 'Aspirin', '75mg', 'Tablet', 'Cardiovascular', 'Low-dose aspirin used to prevent blood clots.', 'H', 6),

                # Respiratory & Anti-Allergic
                ('Allegra 120mg', 'Fexofenadine Hydrochloride', '120mg', 'Tablet', 'Respiratory & Anti-Allergic', 'Antihistamine for allergic rhinitis and hives.', 'H', 215),
                ('Cetzine 10mg', 'Cetirizine Hydrochloride', '10mg', 'Tablet', 'Respiratory & Anti-Allergic', 'Antihistamine for seasonal allergies and sneezing.', 'OTC', 20),
                ('Montair-LC', 'Levocetirizine + Montelukast', '5mg/10mg', 'Tablet', 'Respiratory & Anti-Allergic', 'Combination treatment for allergic asthma and rhinitis.', 'H', 200),
                ('Asthalin Inhaler', 'Salbutamol', '100mcg (200 md)', 'Inhaler', 'Respiratory & Anti-Allergic', 'Bronchodilator for asthma.', 'H', 160),
                ('Budecort 200', 'Budesonide', '200mcg', 'Inhaler', 'Respiratory & Anti-Allergic', 'Corticosteroid inhaler for asthma maintenance.', 'H', 400),

                # Gastrointestinal
                ('Pan 40', 'Pantoprazole Sodium', '40mg', 'Tablet', 'Gastrointestinal', 'Proton pump inhibitor for GERD and acidity.', 'H', 155),
                ('Omez 20', 'Omeprazole', '20mg', 'Capsule', 'Gastrointestinal', 'Acid reducer for heartburn and stomach ulcers.', 'H', 60),
                ('Digene Gel Mint', 'Magnesium Hydroxide + Aluminium Hydroxide', '200ml', 'Syrup', 'Gastrointestinal', 'Antacid suspension for acidity.', 'OTC', 150),

                # Vitamins & Supplements
                ('Limcee 500', 'Ascorbic Acid (Vitamin C)', '500mg', 'Tablet', 'Vitamins & Supplements', 'Chewable Vitamin C supplement.', 'OTC', 25),
                ('Zincovit', 'Multivitamins + Minerals + Zinc', 'Tablet', 'Tablet', 'Vitamins & Supplements', 'Multivitamin and mineral supplement.', 'OTC', 110),
                ('Shelcal 500', 'Calcium + Vitamin D3', '500mg/250 IU', 'Tablet', 'Vitamins & Supplements', 'Calcium and vitamin D supplement.', 'OTC', 120),

                # Item 4: common local needs (ORS for heat/diarrhoea) and second brands for item 14.
                ('Electral ORS Powder', 'Oral Rehydration Salts (WHO formula)', '21.8g sachet', 'Powder', 'Gastrointestinal', 'Oral rehydration salts for dehydration from diarrhoea or heat.', 'OTC', 22),
                ('Calpol 650', 'Paracetamol', '650mg', 'Tablet', 'Antipyretic', 'Fever reducer and pain relief tablet.', 'OTC', 30),
                ('Pantocid 40', 'Pantoprazole Sodium', '40mg', 'Tablet', 'Gastrointestinal', 'Proton pump inhibitor for acidity.', 'H', 160),

                # Demo-data expansion: more common Indian brands. Several brands share a generic
                # and strength, so "Same medicine, other brands" has something to show.
                # Fever / pain
                ('Pacimol 650', 'Paracetamol', '650mg', 'Tablet', 'Antipyretic', 'Fever and pain relief tablet.', 'OTC', 30),
                ('Meftal-Spas', 'Mefenamic Acid + Dicyclomine', '250mg/10mg', 'Tablet', 'Analgesics & Pain Relief', 'Relief of stomach and period cramps.', 'H', 48),
                ('Ibugesic 400', 'Ibuprofen', '400mg', 'Tablet', 'Analgesics & Pain Relief', 'Non-steroidal anti-inflammatory drug (NSAID).', 'H', 20),
                ('Omnigel', 'Diclofenac Diethylamine', '30g', 'Ointment', 'Analgesics & Pain Relief', 'Topical gel for muscle and joint pain.', 'OTC', 125),
                # Children
                ('Calpol 120 Suspension', 'Paracetamol', '120mg/5ml', 'Syrup', 'Antipyretic', 'Paracetamol syrup for children.', 'OTC', 35),
                ('Crocin 120 Suspension', 'Paracetamol', '120mg/5ml', 'Syrup', 'Antipyretic', 'Paracetamol syrup for children.', 'OTC', 38),
                ('Zincovit Drops', 'Multivitamins + Zinc', '15ml', 'Drops', 'Vitamins & Supplements', 'Multivitamin drops for children.', 'OTC', 95),
                ('Colicaid Drops', 'Dicyclomine + Simethicone', '10mg/40mg per ml', 'Drops', 'Gastrointestinal', 'Drops for colic and gas in infants.', 'H', 65),
                # Antibiotics
                ('Novamox 500', 'Amoxicillin Trihydrate', '500mg', 'Capsule', 'Antibiotics', 'Penicillin antibiotic for bacterial infections.', 'H', 90),
                ('Azithral 500', 'Azithromycin Dihydrate', '500mg', 'Tablet', 'Antibiotics', 'Macrolide antibiotic.', 'H', 115),
                ('Ciplox 500', 'Ciprofloxacin Hydrochloride', '500mg', 'Tablet', 'Antibiotics', 'Fluoroquinolone antibiotic.', 'H', 40),
                ('Taxim-O 200', 'Cefixime Trihydrate', '200mg', 'Tablet', 'Antibiotics', 'Third-generation cephalosporin antibiotic.', 'H1', 105),
                ('Levoflox 500', 'Levofloxacin', '500mg', 'Tablet', 'Antibiotics', 'Fluoroquinolone antibiotic.', 'H1', 80),
                ('Moxikind-CV 625', 'Amoxicillin + Clavulanic Acid', '625mg', 'Tablet', 'Antibiotics', 'Penicillin antibiotic with beta-lactamase inhibitor.', 'H', 190),
                ('Metrogyl 400', 'Metronidazole', '400mg', 'Tablet', 'Antibiotics', 'Antibiotic for stomach and dental infections.', 'H', 25),
                # Diabetes
                ('Glyciphage 500', 'Metformin Hydrochloride', '500mg', 'Tablet', 'Antidiabetic', 'Medication for Type 2 diabetes.', 'H', 30),
                ('Gluconorm-G1', 'Glimepiride + Metformin', '1mg/500mg', 'Tablet', 'Antidiabetic', 'Combination tablet for Type 2 diabetes.', 'H', 95),
                ('Istavel 100', 'Sitagliptin Phosphate', '100mg', 'Tablet', 'Antidiabetic', 'DPP-4 inhibitor for glycemic control.', 'H', 420),
                # BP / heart
                ('Telmikind 40', 'Telmisartan', '40mg', 'Tablet', 'Cardiovascular', 'Medicine for high blood pressure.', 'H', 95),
                ('Amlong 5', 'Amlodipine Besylate', '5mg', 'Tablet', 'Cardiovascular', 'Calcium channel blocker for high blood pressure.', 'H', 35),
                ('Storvas 10', 'Atorvastatin Calcium', '10mg', 'Tablet', 'Cardiovascular', 'Statin to lower cholesterol.', 'H', 90),
                ('Losar 50', 'Losartan Potassium', '50mg', 'Tablet', 'Cardiovascular', 'Medicine for high blood pressure.', 'H', 60),
                ('Clopilet 75', 'Clopidogrel', '75mg', 'Tablet', 'Cardiovascular', 'Blood thinner used after heart problems.', 'H', 75),
                # Stomach
                ('Pantop 40', 'Pantoprazole Sodium', '40mg', 'Tablet', 'Gastrointestinal', 'Proton pump inhibitor for acidity.', 'H', 140),
                ('Rablet 20', 'Rabeprazole Sodium', '20mg', 'Tablet', 'Gastrointestinal', 'Proton pump inhibitor for acidity.', 'H', 120),
                ('Gelusil MPS', 'Magnesium Hydroxide + Aluminium Hydroxide + Simethicone', '200ml', 'Syrup', 'Gastrointestinal', 'Antacid liquid for acidity and gas.', 'OTC', 130),
                ('Domstal 10', 'Domperidone', '10mg', 'Tablet', 'Gastrointestinal', 'Medicine for nausea and bloating.', 'H', 35),
                ('Ondem 4', 'Ondansetron', '4mg', 'Tablet', 'Gastrointestinal', 'Prevents nausea and vomiting.', 'H', 55),
                ('Sporlac', 'Lactic Acid Bacillus', '60 million spores', 'Tablet', 'Gastrointestinal', 'Probiotic for loose motions.', 'OTC', 70),
                # Allergy, cough and cold
                ('Okacet 10', 'Cetirizine Hydrochloride', '10mg', 'Tablet', 'Respiratory & Anti-Allergic', 'Antihistamine for allergies and sneezing.', 'OTC', 18),
                ('Montek-LC', 'Levocetirizine + Montelukast', '5mg/10mg', 'Tablet', 'Respiratory & Anti-Allergic', 'Combination treatment for allergic rhinitis.', 'H', 180),
                ('Ascoril LS Syrup', 'Ambroxol + Levosalbutamol + Guaiphenesin', '100ml', 'Syrup', 'Respiratory & Anti-Allergic', 'Cough syrup for wet cough.', 'H', 115),
                ('Benadryl Cough Syrup', 'Diphenhydramine + Ammonium Chloride', '150ml', 'Syrup', 'Respiratory & Anti-Allergic', 'Cough syrup.', 'OTC', 125),
                ('Sinarest', 'Paracetamol + Phenylephrine + Chlorpheniramine', '500mg/10mg/2mg', 'Tablet', 'Respiratory & Anti-Allergic', 'Tablet for cold and blocked nose.', 'OTC', 55),
                ('Otrivin Nasal Drops', 'Xylometazoline', '0.1%', 'Drops', 'Respiratory & Anti-Allergic', 'Nasal drops for a blocked nose.', 'OTC', 110),
                # Vitamins
                ('Becosules', 'Vitamin B Complex + Vitamin C', 'Capsule', 'Capsule', 'Vitamins & Supplements', 'Vitamin B complex and C supplement.', 'OTC', 50),
                ('Neurobion Forte', 'Vitamin B1 + B6 + B12', 'Tablet', 'Tablet', 'Vitamins & Supplements', 'Vitamin B supplement.', 'OTC', 40),
                ('Celin 500', 'Ascorbic Acid (Vitamin C)', '500mg', 'Tablet', 'Vitamins & Supplements', 'Vitamin C supplement.', 'OTC', 22),
                ('Uprise-D3 60K', 'Cholecalciferol (Vitamin D3)', '60000 IU', 'Capsule', 'Vitamins & Supplements', 'Weekly vitamin D3 supplement.', 'OTC', 120),
                # Skin
                ('Candid Cream', 'Clotrimazole', '1% (20g)', 'Ointment', 'Dermatology', 'Antifungal cream.', 'OTC', 110),
                ('Clocip Cream', 'Clotrimazole', '1% (20g)', 'Ointment', 'Dermatology', 'Antifungal cream.', 'OTC', 90),
                ('Betnovate-N', 'Betamethasone + Neomycin', '20g', 'Ointment', 'Dermatology', 'Steroid and antibiotic skin cream.', 'H', 40),
                ('Permite Cream', 'Permethrin', '5% (30g)', 'Ointment', 'Dermatology', 'Cream for scabies.', 'H', 110),
                # First aid
                ('Betadine Ointment', 'Povidone-Iodine', '5% (20g)', 'Ointment', 'Other', 'Antiseptic for cuts and wounds.', 'OTC', 120),
                # Women's health
                ('Folvite 5mg', 'Folic Acid', '5mg', 'Tablet', 'Vitamins & Supplements', 'Folic acid supplement (pregnancy, anaemia).', 'OTC', 40),
                ('Regestrone 5mg', 'Norethisterone', '5mg', 'Tablet', 'Other', 'Hormone tablet for period problems.', 'H', 95),
                # Neurology
                ('Vertin 16', 'Betahistine', '16mg', 'Tablet', 'Neurology & Psychiatry', 'Medicine for vertigo (giddiness).', 'H', 190),
            ]

            saved_medicines = []
            mrp = {}
            for name, gen, strength, form, cat, desc, schedule, price in medicines_catalog:
                med, _ = Medicine.objects.get_or_create(
                    medicine_name=name,
                    defaults={
                        'generic_name': gen,
                        'strength': strength,
                        'dosage_form': form,
                        'category': cat,
                        'description': desc,
                        'schedule': schedule,
                    }
                )
                saved_medicines.append(med)
                mrp[med.pk] = price

            self.stdout.write(self.style.SUCCESS(f"[OK] {len(saved_medicines)} Medicines populated in Master Catalogue."))

            # 5. Inventory Records across the 6 approved pharmacies.
            # Demo stories: Lantus (15) is out of stock everywhere (back-in-stock alert, item 16);
            # Dolo 650 (6) is out at some shops while Calpol 650 (32), the same medicine, is in stock
            # (other brands, item 14); ORS (31) is stocked in every town (item 4).
            approved_pharmacies = [p for p in pharmacies if p.is_approved]
            m = saved_medicines
            stock_patterns = [
                # Clock Tower Medicals, Bapatla: broad stock
                (approved_pharmacies[0], [
                    (m[0], 45), (m[1], 25), (m[6], 120), (m[7], 80), (m[8], 30), (m[12], 50),
                    (m[13], 15), (m[15], 0), (m[16], 35), (m[20], 40), (m[23], 12), (m[25], 60),
                    (m[28], 100), (m[29], 75), (m[31], 150), (m[32], 40),
                ]),
                # Sri Lakshmi Medical Hall, Bapatla (24 hours): some low stock
                (approved_pharmacies[1], [
                    (m[0], 18), (m[2], 30), (m[6], 0), (m[9], 4), (m[10], 22), (m[12], 40),
                    (m[14], 14), (m[15], 0), (m[17], 28), (m[21], 55), (m[22], 6), (m[26], 30),
                    (m[27], 15), (m[30], 45), (m[31], 60), (m[32], 25), (m[33], 20),
                ]),
                # Venkateswara Medical Stores, Chirala
                (approved_pharmacies[2], [
                    (m[1], 35), (m[3], 20), (m[6], 90), (m[8], 45), (m[11], 16), (m[13], 25),
                    (m[16], 30), (m[18], 50), (m[19], 70), (m[23], 0), (m[24], 18), (m[25], 40),
                    (m[28], 80), (m[29], 60), (m[31], 90),
                ]),
                # Church Road Chemists, Chirala: diabetes and heart medicines
                (approved_pharmacies[3], [
                    (m[4], 22), (m[5], 18), (m[6], 0), (m[7], 5), (m[12], 85), (m[13], 32),
                    (m[14], 24), (m[15], 0), (m[17], 40), (m[18], 30), (m[22], 25), (m[25], 50),
                    (m[30], 35), (m[31], 40), (m[32], 60),
                ]),
                # Karlapalem Village Medicals: small village shop
                (approved_pharmacies[4], [
                    (m[0], 10), (m[6], 30), (m[8], 12), (m[12], 20), (m[21], 15), (m[25], 8),
                    (m[27], 6), (m[31], 80),
                ]),
                # Ponnur Health Pharmacy
                (approved_pharmacies[5], [
                    (m[0], 20), (m[1], 15), (m[2], 25), (m[6], 110), (m[8], 20), (m[10], 12),
                    (m[12], 30), (m[16], 22), (m[20], 35), (m[21], 40), (m[23], 5), (m[25], 45),
                    (m[27], 20), (m[28], 60), (m[31], 70), (m[33], 15),
                ]),
            ]

            # 5b. Stock for every approved shop (demo-data expansion). A fixed random seed makes
            # the same data on every run. Big shops list many medicines, village shops only the
            # basics. Rows already set above are kept as they are.
            rng = random.Random(2026)
            shop_by_owner = {p.owner.username: p for p in pharmacies}
            by_name = {med.medicine_name: med for med in saved_medicines}
            stock_size = {
                'clocktower_owner': 55, 'srilakshmi_owner': 40, 'venkateswara_owner': 40,
                'churchroad_owner': 35, 'karlapalem_owner': 12, 'ponnurhealth_owner': 40,
                'busstand_owner': 45, 'srinivasanagar_owner': 25, 'collegeroad_owner': 20,
                'kothapeta_owner': 50, 'vetapalemmarket_owner': 30, 'sairam_owner': 15,
                'itikampadu_owner': 25, 'repalletown_owner': 60, 'azadstreet_owner': 20,
                'harbourroad_owner': 10, 'beachroad_owner': 8, 'pittalavanipalem_owner': 10,
                'parchurmain_owner': 35, 'annapurna_owner': 30,
            }
            village_shops = {'karlapalem_owner', 'sairam_owner', 'harbourroad_owner',
                             'beachroad_owner', 'pittalavanipalem_owner'}
            basics = [
                'Dolo 650', 'Calpol 650', 'Crocin Advance 500', 'Combiflam', 'Electral ORS Powder',
                'Cetzine 10mg', 'Digene Gel Mint', 'Gelusil MPS', 'Betadine Ointment', 'Volini Gel',
                'Benadryl Cough Syrup', 'Sinarest', 'Calpol 120 Suspension', 'Okacet 10', 'Sporlac',
                'Otrivin Nasal Drops', 'Candid Cream', 'Becosules', 'Pan 40', 'Zincovit Drops',
            ]
            # Medicines kept in only one or two shops, so distance matters when searching them.
            rare = {
                'Levoflox 500': ['repalletown_owner'],
                'Istavel 100': ['clocktower_owner', 'repalletown_owner'],
                'Clopilet 75': ['churchroad_owner'],
                'Permite Cream': ['kothapeta_owner'],
                'Regestrone 5mg': ['srilakshmi_owner', 'parchurmain_owner'],
                'Vertin 16': ['ponnurhealth_owner'],
            }
            never_in_stock = {'Lantus Solostar'}  # out of stock everywhere: back-in-stock alert demo
            excluded = set(rare) | never_in_stock

            def random_quantity():
                roll = rng.random()
                if roll < 0.12:
                    return 0                     # out of stock
                if roll < 0.30:
                    return rng.randint(1, 10)    # low stock
                return rng.randint(11, 120)      # in stock

            for pharmacy in approved_pharmacies:
                owner = pharmacy.owner.username
                listed = {med.pk for pat_pharmacy, items in stock_patterns if pat_pharmacy == pharmacy
                          for med, _ in items}
                if owner in village_shops:
                    pool = [by_name[name] for name in basics]
                else:
                    pool = [med for med in saved_medicines if med.medicine_name not in excluded]
                pool = [med for med in pool if med.pk not in listed]
                extra = max(0, stock_size.get(owner, 20) - len(listed))
                chosen = rng.sample(pool, min(extra, len(pool)))
                rows = [(med, random_quantity()) for med in chosen]
                rows += [(by_name[name], rng.randint(2, 30)) for name, owners in rare.items() if owner in owners]
                stock_patterns.append((pharmacy, rows))

            restore_demo_stock(stock_patterns, mrp, now)
            total_inventory_items = Inventory.objects.filter(pharmacy__in=approved_pharmacies).count()

            # Review N34: backdate a few rows so the "updated 24-48h ago" and
            # "over 48h ago" freshness badges can be demonstrated.
            backdate_plan = [
                (approved_pharmacies[0], timedelta(hours=30)),
                (approved_pharmacies[1], timedelta(hours=60)),
                (approved_pharmacies[2], timedelta(hours=72)),
                (shop_by_owner['sairam_owner'], timedelta(hours=40)),       # small shop
                (shop_by_owner['harbourroad_owner'], timedelta(hours=96)),  # village shop
            ]
            for pharmacy, age in backdate_plan:
                ids = list(
                    Inventory.objects.filter(pharmacy=pharmacy).order_by('pk').values_list('pk', flat=True)[:3]
                )
                # .update() bypasses auto_now, so updated_at keeps the old value.
                Inventory.objects.filter(pk__in=ids).update(updated_at=now - age)

            self.stdout.write(self.style.SUCCESS(f"[OK] {total_inventory_items} Sample Inventory records generated."))

            # 6. Sample Availability Requests & Inquiries
            sample_requests = [
                {
                    'customer': customers[0],
                    'pharmacy': approved_pharmacies[0],
                    'medicine': saved_medicines[6],  # Dolo 650
                    'qty': 2,
                    'msg': "Urgent: High fever since evening, can you hold 2 strips?",
                    'status': 'CONFIRMED',
                    'resp': "2 strips reserved at billing counter 2. Please collect by 8:30 PM.",
                },
                {
                    'customer': customers[1],
                    'pharmacy': approved_pharmacies[1],
                    'medicine': saved_medicines[15],  # Insulin Glargine
                    'qty': 1,
                    'msg': "Prescription order. Do you have cold-storage Insulin Glargine pen in stock?",
                    'status': 'UNAVAILABLE',
                    'resp': "Stock currently exhausted. Fresh refrigerated delivery scheduled for tomorrow 10:00 AM.",
                },
                {
                    'customer': customers[2],
                    'pharmacy': approved_pharmacies[0],
                    'medicine': saved_medicines[23],  # Asthalin Inhaler (in stock at Clock Tower)
                    'qty': 1,
                    'msg': "Need Asthalin Inhaler urgently for my father, he has asthma.",
                    'status': 'PENDING',
                    'resp': "",
                },
                {
                    'customer': customers[0],
                    'pharmacy': approved_pharmacies[3],
                    'medicine': saved_medicines[12],  # Glycomet 500
                    'qty': 3,
                    'msg': "Monthly refill of Glycomet 500mg (3 strips).",
                    'status': 'CONFIRMED',
                    'resp': "Confirmed available! Ready for pickup anytime before 10 PM.",
                },
                # Demo-data expansion: one request in each remaining state.
                {
                    'customer': customers[1],
                    'pharmacy': approved_pharmacies[2],
                    'medicine': saved_medicines[1],  # Azithromycin 500mg at Venkateswara
                    'qty': 4,
                    'msg': "Need 4 strips of Azithromycin as per doctor's prescription.",
                    'status': 'PARTIAL',
                    'available': 2,
                    'resp': "Only 2 strips now; more stock expected on Thursday.",
                },
                {
                    'customer': customers[0],
                    'pharmacy': approved_pharmacies[5],
                    'medicine': saved_medicines[23],  # Asthalin Inhaler at Ponnur Health
                    'qty': 3,
                    'msg': "Can you keep 3 Asthalin inhalers?",
                    'status': 'UNAVAILABLE',
                    'resp': "Sorry, the last inhalers are kept for regular patients. Please try Clock Tower Medicals.",
                },
                {
                    'customer': customers[2],
                    'pharmacy': approved_pharmacies[3],
                    'medicine': saved_medicines[12],  # Glycomet 500 at Church Road
                    'qty': 2,
                    'msg': "Will come in the evening for 2 strips.",
                    'status': 'PENDING',
                    'resp': "",
                },
                {
                    'customer': customers[1],
                    'pharmacy': approved_pharmacies[4],
                    'medicine': saved_medicines[31],  # Electral ORS at Karlapalem
                    'qty': 10,
                    'msg': "10 ORS sachets for a family function.",
                    'status': 'CANCELLED',
                    'cancel_reason': AvailabilityRequest.CANCEL_CUSTOMER,
                    'resp': "",
                },
                {
                    'customer': customers[2],
                    'pharmacy': approved_pharmacies[0],
                    'medicine': saved_medicines[25],  # Pan 40 at Clock Tower
                    'qty': 1,
                    'msg': "",
                    'status': 'CONFIRMED',
                    'resp': "Kept at the counter.",
                },
                {
                    'customer': customers[0],
                    'pharmacy': shop_by_owner['repalletown_owner'],
                    'medicine': by_name['Levoflox 500'],  # only stocked in Repalle
                    'qty': 1,
                    'msg': "Is Levoflox 500 available? Doctor prescribed it.",
                    'status': 'PENDING',
                    'resp': "",
                },
            ]

            restore_demo_requests(sample_requests, now)
            self.stdout.write(self.style.SUCCESS(f"[OK] {len(sample_requests)} Sample Availability Requests created."))

            # 7. Sample Notifications (re-runs do not add duplicates, review N34)
            restore_demo_notification(
                customers[0],
                "[DEMO] Clock Tower Medicals confirmed your request for Dolo 650.", now)
            restore_demo_notification(
                customers[1],
                "[DEMO] Sri Lakshmi Medical Hall updated your inquiry status for Insulin Glargine.", now)
            restore_demo_notification(
                approved_pharmacies[0].owner,
                "New urgent availability request received for Asthalin Inhaler from customer3.", now)

            # 8. Example searches (items 21/25), so the "searched but not found" card and the
            # admin statistics have something to show.
            example_searches = [
                ('lantus', 'Bapatla', 0), ('lantus', '', 0), ('lantus', 'Chirala', 0),
                ('insulin', 'Bapatla', 0), ('ors', 'Karlapalem', 2), ('dolo', 'Bapatla', 3),
                ('dolo', '', 5), ('thyronorm', 'Bapatla', 0), ('thyronorm', 'Ponnur', 0),
                ('asthalin', 'Chirala', 0), ('paracetamol', 'Chirala', 4), ('cetzine', '', 2),
                ('levoflox', 'Bapatla', 0), ('levoflox', 'Repalle', 1), ('vertin', 'Chirala', 0),
                ('vertin', '', 1), ('permite', 'Parchur', 0), ('clopilet', 'Repalle', 0),
                ('thyronorm', 'Repalle', 0), ('thyronorm', 'Chirala', 0), ('insulin', 'Ponnur', 0),
                ('ors', 'Suryalanka', 1), ('ors', 'Nizampatnam', 1), ('calpol syrup', 'Vetapalem', 1),
                ('azithromycin', 'Parchur', 2), ('dolo', 'Repalle', 2), ('montair', 'Vetapalem', 0),
                ('regestrone', 'Ponnur', 0), ('istavel', 'Chirala', 0), ('crocin', '', 6),
            ]
            restore_demo_searches(example_searches, now)
            self.stdout.write(self.style.SUCCESS(f"[OK] {len(example_searches)} example searches logged."))

            # 9. v3: home delivery, minimum stock and expiry dates (medicines/demo_extras.py).
            extras = fill_demo_extras(refresh=True)
            self.stdout.write(self.style.SUCCESS(
                f"[OK] v3 demo fields filled now: delivery for {extras['shops_delivery']} shops, "
                f"{extras['expiry_date']} expiry dates ({extras['expired']} expired), "
                f"{extras['min_quantity']} minimum stock values. "
                f"Now set: {describe_state(demo_extras_state())}."
            ))

            self.stdout.write(self.style.SUCCESS("[OK] Demonstration dataset populated successfully!"))
