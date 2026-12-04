"""Tests for the pharmacy-owner and admin improvements (items 5, 15, 20, 21, 22, 25, 26, 27, 29)."""
import datetime
from decimal import Decimal
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from accounts.forms import PharmacyRegistrationForm
from dashboard.exports import safe_cell
from dashboard.services import get_admin_statistics, get_not_found_searches
from inventory.models import Inventory
from inventory.services import import_stock_csv
from medicines.forms import MedicineForm
from medicines.models import Medicine, SearchLog
from pharmacies.models import Pharmacy, PharmacyApprovalLog
from requests_app.models import AvailabilityRequest

User = get_user_model()
PASSWORD = 'SecurePass123!'


def make_owner_and_pharmacy(tag, city='Bapatla', status=Pharmacy.STATUS_APPROVED):
    owner = User.objects.create_user(
        username=f'owner_{tag}', email=f'{tag}@example.com', password=PASSWORD,
        role='PHARMACY', phone_number='9876543210',
    )
    pharmacy = Pharmacy.objects.create(
        owner=owner, pharmacy_name=f'Shop {tag}', registration_number=f'AP-{tag}',
        address='Main Road', city=city, state='Andhra Pradesh', pincode='522101',
        phone_number='9876543210', approval_status=status,
    )
    return owner, pharmacy


def csv_file(text, name='stock.csv'):
    return SimpleUploadedFile(name, text.encode('utf-8'), content_type='text/csv')


class OwnerFeatureTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner, cls.pharmacy = make_owner_and_pharmacy('a')
        cls.other_owner, cls.other_pharmacy = make_owner_and_pharmacy('b', city='Chirala')
        cls.dolo = Medicine.objects.create(
            medicine_name='Dolo 650', generic_name='Paracetamol', strength='650mg', category='Antipyretic',
        )
        cls.ors = Medicine.objects.create(
            medicine_name='Electral ORS Powder', generic_name='ORS', strength='21.8g sachet',
            dosage_form='Powder', category='Gastrointestinal',
        )
        cls.schedule_x = Medicine.objects.create(
            medicine_name='Banned X', generic_name='X', strength='1mg', schedule=Medicine.SCHEDULE_X,
        )

    def setUp(self):
        self.client.login(username='owner_a', password=PASSWORD)

    # Item 5
    def test_add_stock_saves_price(self):
        self.client.post(reverse('inventory_add'), {'medicine': self.dolo.pk, 'quantity': 20, 'price': '32.50'})
        item = Inventory.objects.get(pharmacy=self.pharmacy, medicine=self.dolo)
        self.assertEqual(item.price, Decimal('32.50'))
        response = self.client.get(reverse('inventory_list'))
        self.assertContains(response, '₹32.50')

    def test_negative_price_rejected(self):
        response = self.client.post(reverse('inventory_add'), {'medicine': self.dolo.pk, 'quantity': 5, 'price': '-1'})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Inventory.objects.filter(medicine=self.dolo).exists())

    # Item 20
    def test_quick_buttons_plus_minus_out(self):
        item = Inventory.objects.create(pharmacy=self.pharmacy, medicine=self.dolo, quantity=1)
        url = reverse('inventory_quick_update', args=[item.pk])
        self.client.post(url, {'action': 'plus'})
        item.refresh_from_db()
        self.assertEqual(item.quantity, 2)
        self.client.post(url, {'action': 'out'})
        item.refresh_from_db()
        self.assertEqual((item.quantity, item.availability_status), (0, 'OUT_OF_STOCK'))
        self.client.post(url, {'action': 'minus'})
        item.refresh_from_db()
        self.assertEqual(item.quantity, 0)  # never below 0

    def test_quick_button_keeps_filters_but_no_open_redirect(self):
        item = Inventory.objects.create(pharmacy=self.pharmacy, medicine=self.dolo, quantity=5)
        url = reverse('inventory_quick_update', args=[item.pk])
        response = self.client.post(url, {'action': 'plus', 'next_qs': 'q=dolo&page=2&next=https://evil.example'})
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response['Location'].startswith(reverse('inventory_list') + '?'))
        self.assertIn('q=dolo', response['Location'])
        self.assertNotIn('evil', response['Location'])

    def test_quick_button_other_pharmacy_404_and_get_405(self):
        other_item = Inventory.objects.create(pharmacy=self.other_pharmacy, medicine=self.dolo, quantity=5)
        url = reverse('inventory_quick_update', args=[other_item.pk])
        self.assertEqual(self.client.post(url, {'action': 'plus'}).status_code, 404)
        self.assertEqual(self.client.get(url).status_code, 405)
        other_item.refresh_from_db()
        self.assertEqual(other_item.quantity, 5)

    def test_quick_button_blocked_when_revoked(self):
        item = Inventory.objects.create(pharmacy=self.pharmacy, medicine=self.dolo, quantity=5)
        Pharmacy.objects.filter(pk=self.pharmacy.pk).update(approval_status=Pharmacy.STATUS_REVOKED, is_approved=False)
        self.client.post(reverse('inventory_quick_update', args=[item.pk]), {'action': 'plus'})
        item.refresh_from_db()
        self.assertEqual(item.quantity, 5)

    # Item 22
    def test_csv_import_good_file(self):
        Inventory.objects.create(pharmacy=self.pharmacy, medicine=self.dolo, quantity=1)
        text = 'medicine_name,strength,quantity,price\ndolo 650,650MG,40,32.00\nElectral ORS Powder,,12,\n'
        response = self.client.post(reverse('inventory_upload'), {'csv_file': csv_file(text)}, follow=True)
        self.assertContains(response, 'Imported 2 rows (1 new, 1 updated)')
        self.assertEqual(Inventory.objects.get(pharmacy=self.pharmacy, medicine=self.dolo).quantity, 40)
        self.assertIsNone(Inventory.objects.get(pharmacy=self.pharmacy, medicine=self.ors).price)

    def test_csv_import_all_or_nothing(self):
        text = ('medicine_name,strength,quantity,price\n'
                'Dolo 650,650mg,10,\n'
                'Unknown Pill,5mg,3,\n'
                'Electral ORS Powder,21.8g sachet,-2,abc\n'
                'Banned X,1mg,1,\n')
        created, updated, errors = import_stock_csv(self.pharmacy, csv_file(text))
        self.assertEqual((created, updated), (0, 0))
        self.assertEqual(len(errors), 3)
        self.assertTrue(errors[0].startswith('Row 3:'))
        self.assertIn('quantity cannot be negative', errors[1])
        self.assertIn('Banned X', errors[2])  # Schedule X is not stockable
        self.assertFalse(Inventory.objects.filter(pharmacy=self.pharmacy).exists())

    def test_csv_import_bad_header_and_size_limit(self):
        _, _, errors = import_stock_csv(self.pharmacy, csv_file('name,qty\nDolo,1\n'))
        self.assertIn('header', errors[0])
        big = SimpleUploadedFile('big.csv', b'a' * (1024 * 1024 + 1), content_type='text/csv')
        response = self.client.post(reverse('inventory_upload'), {'csv_file': big})
        self.assertContains(response, 'too big')

    def test_sample_csv_download(self):
        response = self.client.get(reverse('inventory_upload_template'))
        self.assertEqual(response['Content-Type'], 'text/csv; charset=utf-8')
        body = response.content.decode('utf-8-sig')
        self.assertTrue(body.startswith('medicine_name,strength,quantity,price'))
        self.assertIn('Dolo 650,650mg', body)

    # Item 21
    def test_searched_but_not_found_card(self):
        SearchLog.objects.create(query='Azithral', city='bapatla', in_stock_results=0)
        SearchLog.objects.create(query='azithral', city='', in_stock_results=0)
        SearchLog.objects.create(query='Dolo', city='Bapatla', in_stock_results=3)  # found: not shown
        SearchLog.objects.create(query='Far away', city='Ponnur', in_stock_results=0)  # other town
        old = SearchLog.objects.create(query='Old', city='Bapatla', in_stock_results=0)
        SearchLog.objects.filter(pk=old.pk).update(created_at=timezone.now() - datetime.timedelta(days=40))
        rows = get_not_found_searches(self.pharmacy)
        self.assertEqual(rows, [{'search': 'azithral', 'count': 2}])
        response = self.client.get(reverse('pharmacy_dashboard'))
        self.assertContains(response, 'Searched nearby but not found')

    # Item 15
    def test_edit_profile_hours_do_not_need_reapproval(self):
        data = {
            'pharmacy_name': self.pharmacy.pharmacy_name, 'address': self.pharmacy.address,
            'city': self.pharmacy.city, 'state': self.pharmacy.state, 'pincode': self.pharmacy.pincode,
            'phone_number': self.pharmacy.phone_number, 'latitude': '', 'longitude': '',
            'opens_at': '21:00', 'closes_at': '07:00',
        }
        self.client.post(reverse('edit_pharmacy_profile'), data)
        self.pharmacy.refresh_from_db()
        self.assertEqual(self.pharmacy.opens_at, datetime.time(21, 0))
        self.assertEqual(self.pharmacy.approval_status, Pharmacy.STATUS_APPROVED)

    def test_registration_form_has_hours_and_bapatla_placeholders(self):
        form = PharmacyRegistrationForm()
        self.assertIn('opens_at', form.fields)
        self.assertEqual(form.fields['latitude'].widget.attrs['placeholder'], '15.905554')
        self.assertIn('open 24 hours', form.fields['opens_at'].help_text)


class AdminFeatureTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_superuser(
            username='admin_x', email='admin@example.com', password=PASSWORD, role='ADMIN',
        )
        cls.customer = User.objects.create_user(
            username='=cmd|calc', email='c@example.com', password=PASSWORD, role='CUSTOMER',
        )
        cls.owner, cls.pending = make_owner_and_pharmacy('p', status=Pharmacy.STATUS_PENDING)
        cls.med = Medicine.objects.create(medicine_name='Dolo 650', generic_name='Paracetamol', strength='650mg')

    def setUp(self):
        self.client.login(username='admin_x', password=PASSWORD)

    # Item 26
    def test_approve_needs_all_checks(self):
        url = reverse('toggle_pharmacy_approval', args=[self.pending.pk])
        response = self.client.post(url, {'action': 'approve', 'check_licence': 'on', 'check_address': 'on'}, follow=True)
        self.assertContains(response, 'Tick all checks before approving.')
        self.pending.refresh_from_db()
        self.assertEqual(self.pending.approval_status, Pharmacy.STATUS_PENDING)

    def test_approve_with_checks_logs_checklist(self):
        url = reverse('toggle_pharmacy_approval', args=[self.pending.pk])
        self.client.post(url, {'action': 'approve', 'check_licence': 'on', 'check_address': 'on',
                               'check_phone': 'on', 'reason': 'Visited shop'})
        self.pending.refresh_from_db()
        self.assertTrue(self.pending.is_approved)
        log = PharmacyApprovalLog.objects.get(pharmacy=self.pending)
        self.assertEqual(log.reason, 'Checks: licence, address, phone. Visited shop')

    # Item 27
    def test_export_users_has_no_password_and_escapes_formulas(self):
        response = self.client.get(reverse('admin_export', args=['users']))
        self.assertEqual(response.status_code, 200)
        self.assertIn('attachment', response['Content-Disposition'])
        self.assertTrue(response.content.startswith('﻿'.encode('utf-8')))
        body = response.content.decode('utf-8-sig')
        self.assertNotIn('pbkdf2', body)
        self.assertNotIn('assword', body)
        self.assertIn("'=cmd|calc", body)

    def test_export_other_kinds_and_access(self):
        for kind in ('pharmacies', 'requests'):
            self.assertEqual(self.client.get(reverse('admin_export', args=[kind])).status_code, 200)
        self.assertEqual(self.client.get('/dashboard/admin-portal/export/secrets.csv').status_code, 404)
        self.client.logout()
        self.client.login(username='owner_p', password=PASSWORD)
        response = self.client.get(reverse('admin_export', args=['users']))
        self.assertEqual(response.status_code, 302)

    def test_safe_cell(self):
        for value in ('=1+1', '+1', '-1', '@x', '\tx', '\rx'):
            self.assertEqual(safe_cell(value), "'" + value)
        self.assertEqual(safe_cell('Dolo 650'), 'Dolo 650')
        self.assertEqual(safe_cell(None), '')

    # Item 25
    def test_admin_statistics(self):
        SearchLog.objects.create(query='Dolo', in_stock_results=0)
        SearchLog.objects.create(query='dolo', in_stock_results=2)
        approved_owner, approved = make_owner_and_pharmacy('q', city='Chirala')
        old = AvailabilityRequest.objects.create(customer=self.customer, pharmacy=approved, medicine=self.med)
        AvailabilityRequest.objects.filter(pk=old.pk).update(created_at=timezone.now() - datetime.timedelta(hours=30))
        AvailabilityRequest.objects.create(customer=self.customer, pharmacy=approved, medicine=self.med)
        stats = get_admin_statistics()
        self.assertEqual(stats['top_searches'], [{'search': 'dolo', 'count': 2, 'not_found': 1}])
        self.assertEqual(stats['unanswered_count'], 1)
        self.assertEqual([r.pk for r in stats['oldest_unanswered']], [old.pk])
        self.assertEqual(stats['busy_towns'], [{'pharmacy__city': 'Chirala', 'count': 2}])
        response = self.client.get(reverse('admin_dashboard'))
        self.assertContains(response, 'Busy towns')

    # Item 29
    def test_schedule_x_refused(self):
        form = MedicineForm(data={
            'medicine_name': 'Narco', 'generic_name': 'N', 'strength': '1mg', 'dosage_form': 'Tablet',
            'category': 'Other', 'schedule': 'X', 'is_active': True,
        })
        self.assertFalse(form.is_valid())
        self.assertIn('Schedule X medicines cannot be listed on MediFind.', form.errors['schedule'])

    def test_schedule_h_allowed_and_shown_in_catalogue(self):
        response = self.client.post(reverse('add_medicine'), {
            'medicine_name': 'Azithral', 'generic_name': 'Azithromycin', 'strength': '500mg',
            'dosage_form': 'Tablet', 'category': 'Antibiotics', 'schedule': 'H', 'is_active': 'on',
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Medicine.objects.get(medicine_name='Azithral').schedule, 'H')
        self.assertContains(self.client.get(reverse('manage_medicines')), 'Rx &middot; H')

    def test_django_admin_refuses_schedule_x(self):
        response = self.client.post(reverse('admin:medicines_medicine_add'), {
            'medicine_name': 'Narco', 'generic_name': 'N', 'strength': '1mg', 'dosage_form': 'Tablet',
            'category': 'Other', 'schedule': 'X', 'is_active': 'on',
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Medicine.objects.filter(medicine_name='Narco').exists())
