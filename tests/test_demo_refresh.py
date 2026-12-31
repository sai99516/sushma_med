"""seed_data on every deploy: demo data looks recent and complete again, real data is never touched."""
import datetime
import io
import os
import stat
import subprocess
import tempfile
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db.models import F
from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone

from accounts.models import User
from inventory.models import Inventory, StockReport
from medicines.demo_extras import DEMO_OWNER_BY_REG_NO, demo_shops
from medicines.models import Medicine, SearchLog
from pharmacies.models import FavouritePharmacy, Pharmacy, PharmacyApprovalLog
from requests_app.models import AvailabilityRequest, Notification, PrescriptionImage, StockAlert

FORTY_DAYS = datetime.timedelta(days=40)
MODELS = (User, Pharmacy, PharmacyApprovalLog, FavouritePharmacy, Medicine, SearchLog, Inventory, StockReport,
          AvailabilityRequest, Notification, PrescriptionImage, StockAlert)


def refresh():
    call_command('seed_data', stdout=io.StringIO())


def rows(queryset):
    return list(queryset.order_by('pk').values())


def everything(without_passwords=True):
    data = {model.__name__: rows(model.objects.all()) for model in MODELS}
    if without_passwords:  # a new hash of the same password on every run
        for user in data['User']:
            del user['password']
    return data


def shop(reg_no):
    return Pharmacy.objects.get(registration_number=reg_no)


@override_settings(DEBUG=True, PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class DemoRefreshTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        refresh()
        clock = shop('DEMO-AP-BPT-101')
        dolo = Medicine.objects.get(medicine_name='Dolo 650')
        # A real shop (with a name like a demo shop) and a real customer who also uses the demo shops.
        cls.customer = User.objects.create_user('real_customer', 'real@t.test', 'x', role='CUSTOMER')
        owner = User.objects.create_user('real_owner', 'real_owner@t.test', 'x', role='PHARMACY')
        cls.real_shop = Pharmacy.objects.create(
            owner=owner, pharmacy_name='[DEMO] Not a demo shop', registration_number='REAL-1', address='Main Road',
            city='Bapatla', state='Andhra Pradesh', pincode='522101', phone_number='9876543210',
            approval_status='REVOKED')
        Inventory.objects.create(pharmacy=cls.real_shop, medicine=dolo, quantity=3,
                                 expiry_date=timezone.localdate() - FORTY_DAYS)
        Inventory.objects.create(pharmacy=cls.real_shop, medicine=Medicine.objects.get(medicine_name='Pan 40'))
        for pharmacy in (cls.real_shop, clock):
            request = AvailabilityRequest.objects.create(
                customer=cls.customer, pharmacy=pharmacy, medicine=dolo, quantity_requested=2,
                request_message="Urgent: High fever since evening, can you hold 2 strips?")
            PrescriptionImage.objects.create(request=request, image=b'jpeg', size_bytes=4, width=1, height=1)
            Notification.objects.create(user=cls.customer, request=request, message='Your request')
        Notification.objects.create(user=cls.customer,
                                    message="[DEMO] Clock Tower Medicals confirmed your request for Dolo 650.")
        FavouritePharmacy.objects.create(customer=cls.customer, pharmacy=clock)
        StockAlert.objects.create(customer=cls.customer, medicine=dolo)
        StockReport.objects.create(inventory=Inventory.objects.get(pharmacy=clock, medicine=dolo),
                                   reporter=cls.customer)
        SearchLog.objects.create(query='dolo', city='', in_stock_results=5)  # same words as an example search
        # Everything is 40 days old.
        Inventory.objects.update(updated_at=F('updated_at') - FORTY_DAYS)
        for item in Inventory.objects.filter(expiry_date__isnull=False):
            Inventory.objects.filter(pk=item.pk).update(expiry_date=item.expiry_date - FORTY_DAYS)
        SearchLog.objects.update(created_at=F('created_at') - FORTY_DAYS)
        AvailabilityRequest.objects.update(created_at=F('created_at') - FORTY_DAYS,
                                           updated_at=F('updated_at') - FORTY_DAYS)
        Notification.objects.update(created_at=F('created_at') - FORTY_DAYS)

    def real_data(self):
        return {
            'users': rows(User.objects.filter(username__startswith='real_')),
            'shop': rows(Pharmacy.objects.filter(pk=self.real_shop.pk)),
            'stock': rows(Inventory.objects.filter(pharmacy=self.real_shop)),
            'requests': rows(AvailabilityRequest.objects.filter(customer=self.customer)),
            'photos': rows(PrescriptionImage.objects.all()),
            'notifications': rows(Notification.objects.filter(user__username__startswith='real_')),
            'searches': rows(SearchLog.objects.filter(is_demo=False)),
            'alerts': rows(StockAlert.objects.all()),
            'favourites': rows(FavouritePharmacy.objects.all()),
            'reports': rows(StockReport.objects.all()),
            'medicines': rows(Medicine.objects.all()),
        }

    def test_old_demo_data_looks_recent_again(self):
        counts = {m.__name__: m.objects.count() for m in MODELS}
        refresh()
        self.assertEqual({m.__name__: m.objects.count() for m in MODELS}, counts)  # no double rows
        now, today = timezone.now(), timezone.localdate()
        stock = Inventory.objects.filter(pharmacy__in=demo_shops())
        self.assertFalse(stock.filter(updated_at__lt=now - datetime.timedelta(days=5)).exists())
        fresh = stock.filter(updated_at__gte=now - datetime.timedelta(hours=1)).count()
        self.assertEqual(stock.count() - fresh, 15)  # the few rows that show the "24h / 48h ago" badges
        self.assertFalse(stock.filter(expiry_date__isnull=True).exists())
        self.assertLess(stock.filter(expiry_date__lt=today).count(), stock.count() * 0.06)
        self.assertEqual(SearchLog.objects.filter(is_demo=True, created_at__gte=now - datetime.timedelta(hours=1)).count(), 30)
        examples = AvailabilityRequest.objects.filter(customer__username__startswith='customer')
        self.assertEqual(examples.filter(created_at__gte=now - datetime.timedelta(hours=1)).count(), 10)

        self.client.force_login(User.objects.get(username='admin'))
        statistics = self.client.get('/dashboard/admin-portal/').context
        self.assertTrue(statistics['top_searches'])
        self.assertTrue(statistics['busy_towns'])

    def test_real_data_is_unchanged(self):
        # An empty demo row gets stock again: this must not use up the real customer's stock alert.
        Inventory.objects.filter(pharmacy=shop('DEMO-AP-BPT-101')).update(quantity=0, availability_status='OUT_OF_STOCK')
        before = self.real_data()
        refresh()
        self.assertEqual(self.real_data(), before)
        dolo = Inventory.objects.get(pharmacy=shop('DEMO-AP-BPT-101'), medicine__medicine_name='Dolo 650')
        self.assertEqual((dolo.quantity, dolo.availability_status), (120, 'IN_STOCK'))

    def test_renamed_revoked_and_approved_shops_are_restored(self):
        renamed, revoked, pending = shop('DEMO-AP-BPT-101'), shop('DEMO-AP-CRL-103'), shop('DEMO-AP-BPT-107')
        Pharmacy.objects.filter(pk=renamed.pk).update(
            pharmacy_name='Joke Shop', address='Nowhere', city='Paris', latitude=None, delivers=False,
            closed_on=timezone.localdate(), approval_status='PENDING', is_approved=False)
        Pharmacy.objects.filter(pk=revoked.pk).update(approval_status='REVOKED', is_approved=False)
        Pharmacy.objects.filter(pk=pending.pk).update(approval_status='APPROVED', is_approved=True)
        User.objects.filter(username='clocktower_owner').update(email='joke@t.test', first_name='Joke', is_active=False)
        before = Inventory.objects.count()
        refresh()
        for item in (renamed, revoked, pending):
            item.refresh_from_db()
        self.assertEqual((renamed.pharmacy_name, renamed.city, renamed.delivers, renamed.closed_on, renamed.is_approved),
                         ('[DEMO] Clock Tower Medicals', 'Bapatla', True, None, True))
        self.assertIsNotNone(renamed.latitude)
        self.assertEqual((revoked.approval_status, revoked.is_approved), ('APPROVED', True))
        self.assertEqual((pending.approval_status, pending.is_approved), ('PENDING', False))
        self.assertEqual(set(demo_shops().filter(is_approved=False).values_list('registration_number', flat=True)),
                         {'DEMO-AP-BPT-107', 'DEMO-AP-RPL-122'})
        self.assertEqual(PharmacyApprovalLog.objects.count(), 3)
        self.assertEqual(Inventory.objects.count(), before)  # the stock plan did not move to other shops
        owner = User.objects.get(username='clocktower_owner')
        self.assertEqual((owner.email, owner.is_active), ('clocktower@medifind.test', True))

    def test_two_runs_give_the_same_result(self):
        Pharmacy.objects.filter(registration_number='DEMO-AP-CRL-103').update(approval_status='REVOKED', is_approved=False)
        now = timezone.now()
        with mock.patch('django.utils.timezone.now', return_value=now):
            refresh()
            first = everything()
            refresh()
        self.assertEqual(everything(), first)

    def test_a_visitors_request_with_a_demo_account_is_kept(self):
        original = AvailabilityRequest.objects.get(customer__username='customer3', medicine__medicine_name='Pan 40')
        extra = AvailabilityRequest.objects.create(
            customer=original.customer, pharmacy=original.pharmacy, medicine=original.medicine, status='CANCELLED')
        PrescriptionImage.objects.create(request=extra, image=b'jpeg', size_bytes=4, width=1, height=1)
        before = rows(AvailabilityRequest.objects.filter(pk=extra.pk))
        refresh()
        self.assertEqual(rows(AvailabilityRequest.objects.filter(pk=extra.pk)), before)

    def test_searches_from_before_the_mark_are_not_doubled(self):
        SearchLog.objects.update(is_demo=False)  # as on the live database after the migration
        refresh()
        self.assertEqual((SearchLog.objects.filter(is_demo=True).count(), SearchLog.objects.count()), (30, 31))

    def test_unknown_searches_are_never_marked(self):
        SearchLog.objects.all().delete()
        for i in range(40):
            SearchLog.objects.create(query=f'real {i}')
        before = rows(SearchLog.objects.all())
        refresh()
        self.assertEqual(rows(SearchLog.objects.filter(is_demo=False)), before)

    def test_a_failing_step_changes_nothing(self):
        Pharmacy.objects.filter(registration_number='DEMO-AP-BPT-101').update(pharmacy_name='Joke Shop')
        before = everything(without_passwords=False)
        with mock.patch('medicines.management.commands.seed_data.fill_demo_extras', side_effect=RuntimeError('broken')):
            with self.assertRaises(RuntimeError):
                refresh()
        self.assertEqual(everything(without_passwords=False), before)

    def test_a_real_person_with_a_demo_name_stops_the_refresh(self):
        User.objects.get(username='customer1').delete()  # a visitor can delete this account
        User.objects.create_user('customer1', 'somebody@t.test', 'x', role='CUSTOMER')
        before = everything(without_passwords=False)
        with self.assertRaisesMessage(CommandError, "'customer1' exists, but it is not marked as a demo account"):
            refresh()
        self.assertEqual(everything(without_passwords=False), before)

    def test_a_real_shop_with_a_demo_number_stops_the_refresh(self):
        Pharmacy.objects.filter(registration_number='DEMO-AP-BPT-101').update(registration_number='OTHER')
        Pharmacy.objects.filter(pk=self.real_shop.pk).update(registration_number='DEMO-AP-BPT-101')
        before = everything(without_passwords=False)
        with self.assertRaisesMessage(CommandError, "does not belong to 'clocktower_owner'"):
            refresh()
        self.assertEqual(everything(without_passwords=False), before)

    def test_every_demo_shop_has_the_safe_mark(self):
        self.assertEqual(len(DEMO_OWNER_BY_REG_NO), 22)
        self.assertEqual(demo_shops().count(), 22)
        self.assertNotIn(self.real_shop, demo_shops())

    @override_settings(DEBUG=False)
    def test_demo_seed_off_changes_nothing(self):
        before = everything(without_passwords=False)
        with mock.patch.dict(os.environ, {'DEMO_SEED': 'False', 'DEMO_ADMIN_PASSWORD': 'long-enough-password'}):
            with self.assertRaises(CommandError):
                refresh()
        self.assertEqual(everything(without_passwords=False), before)


class BuildScriptDemoTests(SimpleTestCase):
    """Runs build.sh with stand-ins for python and pip that only write down how they were called."""

    def build(self, demo_seed, seed_exit_code=0):
        with tempfile.TemporaryDirectory() as folder:
            log = Path(folder) / 'calls.log'
            for name in ('python', 'pip'):
                script = Path(folder) / name
                script.write_text(f'#!/bin/sh\necho "{name} $*" >> "{log}"\n'
                                  f'case "$*" in *seed_data*) exit {seed_exit_code};; esac\n')
                script.chmod(script.stat().st_mode | stat.S_IEXEC)
            env = {**os.environ, 'PATH': f"{folder}:{os.environ['PATH']}", 'DEMO_SEED': demo_seed, 'RENDER': ''}
            result = subprocess.run(['bash', 'build.sh'], cwd=settings.BASE_DIR, env=env, text=True,
                                    capture_output=True, timeout=30)
            return result, log.read_text()

    def test_demo_seed_on(self):
        result, calls = self.build('True')
        self.assertEqual(result.returncode, 0)
        self.assertEqual(calls.count('seed_data'), 1)

    def test_demo_seed_off_does_nothing(self):
        result, calls = self.build('False')
        self.assertEqual(result.returncode, 0)
        self.assertNotIn('demo', calls)
        self.assertNotIn('seed', calls)

    def test_failure_stops_the_build_with_a_clear_error(self):
        result, _ = self.build('True', seed_exit_code=1)
        self.assertEqual(result.returncode, 1)
        self.assertIn('ERROR: The demo data could not be refreshed', result.stderr)
        self.assertNotIn('Build completed', result.stdout)
