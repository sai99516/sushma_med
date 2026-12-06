"""
v3.0.1: the live upgrade path for fill_demo_extras.

The live database was created by the v2 seed data; the v3 migrations then added the new columns
(delivers with db_default=False, delivery_radius_km / min_quantity / expiry_date as NULL). This test
builds exactly that: it migrates back to the v2 schema, writes v2-style [DEMO] data with the
historical models, migrates forward to v3 and runs the command. The first run must fill the demo
values, a second run must change nothing.
"""
import datetime
import io

from django.core.management import call_command
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import SimpleTestCase, TransactionTestCase, override_settings
from django.utils import timezone

from inventory.models import Inventory
from pharmacies.models import Pharmacy

V2_STATE = [
    ('pharmacies', '0007_improvements'),
    ('inventory', '0004_improvements'),
    ('requests_app', '0005_improvements'),
]


def _migrate(targets):
    executor = MigrationExecutor(connection)
    executor.loader.build_graph()
    executor.migrate(targets)
    return executor.loader.project_state(targets).apps


@override_settings(DEBUG=True)
class FillDemoExtrasAfterV2UpgradeTests(TransactionTestCase):
    def setUp(self):
        old = _migrate(V2_STATE)
        User = old.get_model('accounts', 'User')
        OldPharmacy = old.get_model('pharmacies', 'Pharmacy')
        OldMedicine = old.get_model('medicines', 'Medicine')
        OldInventory = old.get_model('inventory', 'Inventory')

        def shop(username, name, reg_no):
            owner = User.objects.create(username=username, email=f'{username}@t.test', role='PHARMACY')
            return OldPharmacy.objects.create(
                owner=owner, pharmacy_name=name, registration_number=reg_no, address='Main Road',
                city='Bapatla', state='Andhra Pradesh', pincode='522101', phone_number='9876543210',
                latitude='15.904500', longitude='80.467500', is_approved=True, approval_status='APPROVED',
            )

        clock = shop('clocktower_owner', '[DEMO] Clock Tower Medicals', 'DEMO-AP-BPT-101')
        church = shop('churchroad_owner', '[DEMO] Church Road Chemists', 'DEMO-AP-CRL-104')
        village = shop('karlapalem_owner', '[DEMO] Karlapalem Village Medicals', 'DEMO-AP-KLP-105')
        real = shop('real_owner', 'Real Medicals', 'REAL-1')
        names = ['Dolo 650'] + [f'Med {i}' for i in range(9)]
        for i, name in enumerate(names):
            med = OldMedicine.objects.create(medicine_name=name, generic_name='Generic', strength=f'{i}mg')
            for pharmacy in (clock, church, village, real):
                OldInventory.objects.create(pharmacy=pharmacy, medicine=med, quantity=3 + i, price=10)

        _migrate(MigrationExecutor(connection).loader.graph.leaf_nodes())

    def run_command(self):
        out = io.StringIO()
        call_command('fill_demo_extras', stdout=out)
        return out.getvalue()

    def snapshot(self):
        shops = list(Pharmacy.objects.order_by('pk').values_list('delivers', 'delivery_radius_km', 'closed_on'))
        rows = list(Inventory.objects.order_by('pk').values_list(
            'quantity', 'price', 'min_quantity', 'expiry_date', 'updated_at'))
        return shops, rows

    def test_v2_data_with_v3_defaults_is_filled_once(self):
        # The state right after the v3 migrations on the live database.
        self.assertFalse(Pharmacy.objects.filter(delivers=True).exists())
        self.assertFalse(Inventory.objects.filter(expiry_date__isnull=False).exists())
        self.assertFalse(Inventory.objects.filter(min_quantity__isnull=False).exists())

        out = self.run_command()
        self.assertIn('delivery for 2 of 3 [DEMO] shops', out)
        self.assertIn('expiry date on 30 of 30 stock rows', out)
        self.assertIn('now set: 2 [DEMO] shops deliver, 30 stock rows have an expiry date', out)

        by_reg = {p.registration_number: p for p in Pharmacy.objects.all()}
        self.assertEqual((by_reg['DEMO-AP-BPT-101'].delivers, by_reg['DEMO-AP-BPT-101'].delivery_radius_km), (True, 5))
        self.assertEqual((by_reg['DEMO-AP-CRL-104'].delivers, by_reg['DEMO-AP-CRL-104'].delivery_radius_km), (True, 4))
        self.assertFalse(by_reg['DEMO-AP-KLP-105'].delivers)  # village shop: not in the delivery list
        self.assertFalse(by_reg['REAL-1'].delivers)            # not a [DEMO] shop
        self.assertFalse(Inventory.objects.filter(pharmacy__pharmacy_name__startswith='[DEMO]',
                                                  expiry_date__isnull=True).exists())
        self.assertFalse(Inventory.objects.filter(pharmacy=by_reg['REAL-1'], expiry_date__isnull=False).exists())
        self.assertFalse(Inventory.objects.filter(pharmacy=by_reg['REAL-1'], min_quantity__isnull=False).exists())
        # Showcase shop: 1 expired, 2 expiring soon, 2 below minimum; Dolo 650 never expired.
        clock_rows = list(Inventory.objects.filter(pharmacy=by_reg['DEMO-AP-BPT-101']).select_related('medicine'))
        self.assertEqual(sum(r.is_expired for r in clock_rows), 1)
        self.assertGreaterEqual(sum(r.expires_soon for r in clock_rows), 2)
        self.assertGreaterEqual(sum(r.is_below_minimum for r in clock_rows), 2)
        self.assertFalse(next(r for r in clock_rows if r.medicine.medicine_name == 'Dolo 650').is_expired)
        self.assertTrue(all(r.expiry_date > timezone.localdate() - datetime.timedelta(days=61) for r in clock_rows))

        # An owner changes a demo value after the fill; the next deploy must keep it.
        Pharmacy.objects.filter(pk=by_reg['DEMO-AP-CRL-104'].pk).update(delivers=False)
        before = self.snapshot()
        out = self.run_command()  # the next deploy
        self.assertIn('delivery for 0 of 3 [DEMO] shops; minimum stock on 0 and expiry date on 0 of 30', out)
        self.assertIn('now set: 1 [DEMO] shops deliver, 30 stock rows have an expiry date', out)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual((Pharmacy.objects.count(), Inventory.objects.count()), (4, 40))  # nothing deleted


class FaviconTests(SimpleTestCase):
    def test_root_favicon_redirects_to_the_app_icon(self):
        resp = self.client.get('/favicon.ico')
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(resp['Location'].endswith('.ico') and '/images/favicon' in resp['Location'])
        self.assertIn('max-age=86400', resp['Cache-Control'])
        self.assertEqual(self.client.get(resp['Location']).status_code, 200)
