import os

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from datetime import time, timedelta

from django.db import transaction
from django.utils import timezone
from inventory.models import Inventory
from medicines.models import Medicine, SearchLog
from pharmacies.models import Pharmacy
from requests_app.models import AvailabilityRequest, Notification

User = get_user_model()

class Command(BaseCommand):
    help = "Populate demonstration dataset for MediFind final-year project presentation."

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
            admin_user.set_password(admin_password)
            admin_user.save()
            self.stdout.write(self.style.SUCCESS("[OK] Admin user created: admin" + (" / admin123" if settings.DEBUG else "")))

            # 2. Customer Accounts (items 4: Telugu names, local mobile numbers)
            customers_data = [
                ('customer1', 'customer1@medifind.test', '+91 9849011111', 'Ravi', 'Teja'),
                ('customer2', 'customer2@medifind.test', '+91 9849022222', 'Lakshmi', 'Prasanna'),
                ('customer3', 'customer3@medifind.test', '+91 9849033333', 'Srinivasa', 'Rao'),
            ]
            customers = []
            for username, email, phone, first, last in customers_data:
                c_user, _ = User.objects.get_or_create(
                    username=username,
                    defaults={
                        'email': email,
                        'role': 'CUSTOMER',
                        'phone_number': phone,
                        'first_name': first,
                        'last_name': last,
                    }
                )
                c_user.set_password('password123')
                c_user.save()
                customers.append(c_user)
            self.stdout.write(self.style.SUCCESS(f"[OK] {len(customers)} Customer accounts created (password: password123)"))

            # 3. Pharmacy Owners & Pharmacies (items 1-4): 6 approved + 1 pending in Bapatla,
            # Chirala, Karlapalem and Ponnur. Names are made up and marked [DEMO]. Each shop sits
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
            ]

            pharmacies = []
            for spec in pharmacies_specs:
                p_user, _ = User.objects.get_or_create(
                    username=spec['owner_username'],
                    defaults={
                        'email': spec['email'],
                        'role': 'PHARMACY',
                        'phone_number': spec['phone'],
                    }
                )
                p_user.set_password('password123')
                p_user.save()

                pharmacy, _ = Pharmacy.objects.get_or_create(
                    registration_number=spec['reg_no'],
                    defaults={
                        'owner': p_user,
                        'pharmacy_name': spec['name'],
                        'address': spec['address'],
                        'city': spec['city'],
                        'state': 'Andhra Pradesh',
                        'pincode': spec['pincode'],
                        'phone_number': spec['phone'],
                        'latitude': spec['lat'],
                        'longitude': spec['lng'],
                        'opens_at': spec['hours'][0],
                        'closes_at': spec['hours'][1],
                        'is_approved': spec['approved'],
                    }
                )
                pharmacies.append(pharmacy)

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

            total_inventory_items = 0
            for pharmacy, items in stock_patterns:
                for med, qty in items:
                    inv, created = Inventory.objects.get_or_create(
                        pharmacy=pharmacy,
                        medicine=med,
                        defaults={'quantity': qty, 'price': mrp[med.pk]}
                    )
                    if not created and (inv.quantity != qty or inv.price is None):
                        inv.quantity = qty
                        inv.price = inv.price or mrp[med.pk]
                        inv.save()
                    total_inventory_items += 1

            # Review N34: backdate a few rows so the "updated 24-48h ago" and
            # "over 48h ago" freshness badges can be demonstrated.
            now = timezone.now()
            backdate_plan = [
                (approved_pharmacies[0], timedelta(hours=30)),
                (approved_pharmacies[1], timedelta(hours=60)),
                (approved_pharmacies[2], timedelta(hours=72)),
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
            ]

            for s_req in sample_requests:
                req, _ = AvailabilityRequest.objects.get_or_create(
                    customer=s_req['customer'],
                    pharmacy=s_req['pharmacy'],
                    medicine=s_req['medicine'],
                    defaults={
                        'quantity_requested': s_req['qty'],
                        'request_message': s_req['msg'],
                        'status': s_req['status'],
                        'pharmacy_response': s_req['resp'],
                    }
                )

            self.stdout.write(self.style.SUCCESS(f"[OK] {len(sample_requests)} Sample Availability Requests created."))

            # 7. Sample Notifications (get_or_create so re-runs do not add duplicates, review N34)
            Notification.objects.get_or_create(
                user=customers[0],
                message="[DEMO] Clock Tower Medicals confirmed your request for Dolo 650."
            )
            Notification.objects.get_or_create(
                user=customers[1],
                message="[DEMO] Sri Lakshmi Medical Hall updated your inquiry status for Insulin Glargine."
            )
            Notification.objects.get_or_create(
                user=approved_pharmacies[0].owner,
                message="New urgent availability request received for Asthalin Inhaler from customer3."
            )

            # 8. Example searches (items 21/25), so the "searched but not found" card and the
            # admin statistics have something to show. Only added once.
            if not SearchLog.objects.exists():
                example_searches = [
                    ('lantus', 'Bapatla', 0), ('lantus', '', 0), ('lantus', 'Chirala', 0),
                    ('insulin', 'Bapatla', 0), ('ors', 'Karlapalem', 2), ('dolo', 'Bapatla', 3),
                    ('dolo', '', 5), ('thyronorm', 'Bapatla', 0), ('thyronorm', 'Ponnur', 0),
                    ('asthalin', 'Chirala', 0), ('paracetamol', 'Chirala', 4), ('cetzine', '', 2),
                ]
                for query, city, found in example_searches:
                    SearchLog.objects.create(query=query, city=city, in_stock_results=found)
                self.stdout.write(self.style.SUCCESS(f"[OK] {len(example_searches)} example searches logged."))

            self.stdout.write(self.style.SUCCESS("[OK] Demonstration dataset populated successfully!"))
