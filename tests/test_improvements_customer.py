"""Tests for the customer-facing improvements (items 5, 12-16, 18, 21/25, 28-30, 32)."""
import datetime
from decimal import Decimal
from unittest import mock

from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from inventory.models import Inventory
from medicines.models import Medicine, SearchLog
from pharmacies.models import Pharmacy
from requests_app.models import Notification, StockAlert
from requests_app.services import send_back_in_stock_alerts

PRESCRIPTION_NOTE = "Prescription medicine: MediFind only shows pharmacy-reported availability."
NOT_A_SHOP_NOTE = "MediFind does not sell medicines. It shows pharmacy-reported stock; buy at the pharmacy, or ask a shop that delivers."  # v3


def _user(username, role='CUSTOMER'):
    return User.objects.create_user(username=username, email=f'{username}@t.test', password='x', role=role)


def _pharmacy(username, name, approved=True, **extra):
    data = dict(
        owner=_user(username, role='PHARMACY'), pharmacy_name=name, registration_number=f'LIC-{username}',
        address='Main Road', city='Bapatla', state='Andhra Pradesh', pincode='522101',
        phone_number='9876543210', latitude=Decimal('15.904500'), longitude=Decimal('80.467500'),
        approval_status='APPROVED' if approved else 'PENDING',
    )
    data.update(extra)
    return Pharmacy.objects.create(**data)


def _medicine(name, generic='Paracetamol', strength='650mg', **extra):
    return Medicine.objects.create(medicine_name=name, generic_name=generic, strength=strength, **extra)


class CustomerImprovementsBase(TestCase):
    def setUp(self):
        self.pharmacy = _pharmacy('owner1', 'Sri Sai Medicals')
        self.dolo = _medicine('Dolo 650')
        self.calpol = _medicine('Calpol 650', generic='paracetamol', strength='650MG')
        self.stock = Inventory.objects.create(
            pharmacy=self.pharmacy, medicine=self.dolo, quantity=20, price=Decimal('32.5')
        )
        self.customer = _user('cust1')

    def detail(self, medicine=None):
        return self.client.get(reverse('medicine_detail', args=[(medicine or self.dolo).pk]))

    def pharmacy_page(self, pharmacy=None):
        return self.client.get(reverse('pharmacy_detail', args=[(pharmacy or self.pharmacy).pk]))


class PriceTests(CustomerImprovementsBase):
    """Item 5: MRP shown on search, medicine detail and pharmacy detail."""

    def test_price_shown_everywhere(self):
        for resp in (self.client.get(reverse('search_medicines'), {'q': 'Dolo'}), self.detail(), self.pharmacy_page()):
            self.assertContains(resp, 'MRP &#8377;32.50')

    def test_no_price_no_label(self):
        Inventory.objects.filter(pk=self.stock.pk).update(price=None)
        self.assertNotContains(self.detail(), 'MRP &#8377;')


class DirectionsAndWhatsAppTests(CustomerImprovementsBase):
    """Items 12 and 13."""

    def test_directions_links(self):
        url = 'https://www.google.com/maps/dir/?api=1&amp;destination=15.904500,80.467500'
        self.assertContains(self.detail(), url)
        self.assertContains(self.client.get(reverse('search_medicines'), {'q': 'Dolo'}), url)
        self.assertContains(self.pharmacy_page(), 'https://www.google.com/maps/dir/?api=1&amp;destination=15.9045,80.4675')

    def test_whatsapp_link_with_prefilled_text(self):
        self.assertContains(self.pharmacy_page(), 'href="https://wa.me/919876543210"')
        self.assertContains(self.detail(), 'https://wa.me/919876543210?text=Hi%2C%20is%20Dolo%20650%20available%3F')

    def test_no_whatsapp_for_landline(self):
        Pharmacy.objects.filter(pk=self.pharmacy.pk).update(phone_number='08643224455')
        # v3 feature 9: the page still has a "Share on WhatsApp" link (wa.me/?text=), but no chat link to the shop.
        self.assertNotContains(self.pharmacy_page(), 'https://wa.me/9')


class OtherBrandsTests(CustomerImprovementsBase):
    """Item 14."""

    def test_other_brand_listed_with_pharmacy_count(self):
        Inventory.objects.create(pharmacy=self.pharmacy, medicine=self.calpol, quantity=5)
        other = _pharmacy('owner2', 'Other Shop')
        Inventory.objects.create(pharmacy=other, medicine=self.calpol, quantity=0)  # out of stock: not counted
        resp = self.detail()
        brands = list(resp.context['other_brands'])
        self.assertEqual([m.medicine_name for m in brands], ['Calpol 650'])
        self.assertEqual(brands[0].pharmacy_count, 1)
        self.assertContains(resp, 'Same medicine, other brands')

    def test_excludes_other_strength_inactive_and_schedule_x(self):
        _medicine('Dolo 500', strength='500mg')
        _medicine('Old Brand 650', is_active=False)
        _medicine('Banned 650', schedule='X')
        names = [m.medicine_name for m in self.detail().context['other_brands']]
        self.assertEqual(names, ['Calpol 650'])


class OpenNowTests(CustomerImprovementsBase):
    """Item 15."""

    def test_hours_and_open_badge(self):
        Pharmacy.objects.filter(pk=self.pharmacy.pk).update(
            opens_at=datetime.time(8, 0), closes_at=datetime.time(22, 0)
        )
        with mock.patch.object(Pharmacy, 'is_open_now', new_callable=mock.PropertyMock, return_value=True):
            resp = self.pharmacy_page()
            self.assertContains(resp, '8:00 AM &ndash; 10:00 PM')
            self.assertContains(resp, 'Open now')
            self.assertContains(self.detail(), 'Open now')
            self.assertContains(self.client.get(reverse('pharmacy_discovery')), 'Open now')
        with mock.patch.object(Pharmacy, 'is_open_now', new_callable=mock.PropertyMock, return_value=False):
            self.assertContains(self.pharmacy_page(), 'Closed now')

    def test_24_hours_and_no_hours(self):
        self.assertNotContains(self.pharmacy_page(), 'Opening hours')
        Pharmacy.objects.filter(pk=self.pharmacy.pk).update(
            opens_at=datetime.time(0, 0), closes_at=datetime.time(0, 0)
        )
        resp = self.pharmacy_page()
        self.assertContains(resp, 'Open 24 hours')
        self.assertContains(resp, 'Open now')


class StockAlertTests(CustomerImprovementsBase):
    """Item 16."""

    def setUp(self):
        super().setUp()
        Inventory.objects.filter(pk=self.stock.pk).update(quantity=0, availability_status='OUT_OF_STOCK')

    def test_button_states(self):
        self.assertContains(self.detail(), 'Log in to get an alert')
        self.client.force_login(self.customer)
        self.assertContains(self.detail(), 'Notify me when back in stock')
        StockAlert.objects.create(customer=self.customer, medicine=self.dolo)
        self.assertContains(self.detail(), 'Cancel alert')

    def test_no_button_when_in_stock(self):
        Inventory.objects.filter(pk=self.stock.pk).update(quantity=3)
        self.client.force_login(self.customer)
        self.assertNotContains(self.detail(), 'Notify me when back in stock')

    def test_add_and_remove_views(self):
        self.client.force_login(self.customer)
        add_url = reverse('stock_alert_add', args=[self.dolo.pk])
        self.assertEqual(self.client.get(add_url).status_code, 405)
        resp = self.client.post(add_url)
        self.assertRedirects(resp, reverse('medicine_detail', args=[self.dolo.pk]))
        self.assertTrue(StockAlert.objects.filter(customer=self.customer, medicine=self.dolo).exists())
        self.client.post(reverse('stock_alert_remove', args=[self.dolo.pk]))
        self.assertFalse(StockAlert.objects.exists())

    def test_only_customers(self):
        self.client.force_login(self.pharmacy.owner)
        self.client.post(reverse('stock_alert_add', args=[self.dolo.pk]))
        self.client.logout()
        resp = self.client.post(reverse('stock_alert_add', args=[self.dolo.pk]))
        self.assertEqual(resp.status_code, 302)
        self.assertIn(reverse('login'), resp['Location'])
        self.assertFalse(StockAlert.objects.exists())

    def test_restock_sends_notification_once(self):
        StockAlert.objects.create(customer=self.customer, medicine=self.dolo)
        stock = Inventory.objects.get(pk=self.stock.pk)
        stock.quantity = 15
        stock.save()
        note = Notification.objects.get(user=self.customer)
        self.assertEqual(
            note.message, 'Dolo 650 is back in stock at Sri Sai Medicals, Bapatla (pharmacy-reported).'
        )
        self.assertFalse(StockAlert.objects.exists())
        stock.quantity = 30  # 15 -> 30 is not "back in stock"
        stock.save()
        self.assertEqual(Notification.objects.count(), 1)

    def test_unapproved_pharmacy_sends_nothing(self):
        StockAlert.objects.create(customer=self.customer, medicine=self.dolo)
        pending = _pharmacy('owner3', 'Pending Shop', approved=False)
        Inventory.objects.create(pharmacy=pending, medicine=self.dolo, quantity=50)
        self.assertEqual(Notification.objects.count(), 0)
        self.assertEqual(StockAlert.objects.count(), 1)
        self.assertEqual(send_back_in_stock_alerts(Inventory.objects.get(pharmacy=pending)), 0)


class SuggestionTests(CustomerImprovementsBase):
    """Item 18."""

    def test_suggest_endpoint(self):
        _medicine('Narco 650', schedule='X')
        resp = self.client.get(reverse('medicine_suggest'), {'q': 'paracet'})
        self.assertEqual(resp.json(), {'suggestions': ['Calpol 650', 'Dolo 650']})
        self.assertEqual(self.client.get(reverse('medicine_suggest'), {'q': 'd'}).json(), {'suggestions': []})

    def test_did_you_mean(self):
        resp = self.client.get(reverse('search_medicines'), {'q': 'paracetmol'})
        self.assertEqual(resp.context['total_results'], 0)
        self.assertIn('paracetamol', resp.context['suggestions'])
        self.assertContains(resp, 'Did you mean')

    def test_datalist_on_search_page(self):
        resp = self.client.get(reverse('search_medicines'))
        self.assertContains(resp, 'list="medicine-suggestions"')
        self.assertContains(resp, '<datalist id="medicine-suggestions">')


class SearchLogTests(CustomerImprovementsBase):
    """Items 21/25."""

    def test_logs_first_page_with_in_stock_count(self):
        other = _pharmacy('owner2', 'Other Shop')
        Inventory.objects.create(pharmacy=other, medicine=self.dolo, quantity=0)
        self.client.get(reverse('search_medicines'), {'q': '  DOLO ', 'city': 'Bapatla'})
        log = SearchLog.objects.get()
        self.assertEqual((log.query, log.city, log.in_stock_results), ('dolo', 'Bapatla', 1))

    def test_no_log_without_query_or_on_later_pages(self):
        self.client.get(reverse('search_medicines'))
        self.client.get(reverse('search_medicines'), {'q': 'dolo', 'page': '2'})
        self.assertFalse(SearchLog.objects.exists())


class PrescriptionAndScheduleXTests(CustomerImprovementsBase):
    """Items 28 and 29."""

    def test_prescription_badge_and_note(self):
        rx = _medicine('Azee 500', generic='Azithromycin', strength='500mg', schedule='H')
        Inventory.objects.create(pharmacy=self.pharmacy, medicine=rx, quantity=12)
        resp = self.detail(rx)
        self.assertContains(resp, 'Prescription needed')
        self.assertContains(resp, PRESCRIPTION_NOTE)
        self.assertContains(self.client.get(reverse('search_medicines'), {'q': 'Azee'}), 'Prescription needed')
        self.assertContains(self.pharmacy_page(), 'Prescription needed')
        self.assertNotContains(self.detail(), PRESCRIPTION_NOTE)  # OTC

    def test_schedule_x_hidden_from_public(self):
        narco = _medicine('Narco 10', generic='Narcotic', strength='10mg', schedule='X')
        Inventory.objects.create(pharmacy=self.pharmacy, medicine=narco, quantity=12)
        self.assertEqual(self.detail(narco).status_code, 404)
        self.assertNotContains(self.client.get(reverse('search_medicines'), {'q': 'Narco'}), 'Narco 10')
        self.assertNotContains(self.pharmacy_page(), 'Narco 10')


class LicenceAndNoteTests(CustomerImprovementsBase):
    """Items 30 and 32."""

    def test_licence_public_on_shop_page_only(self):
        self.assertContains(self.pharmacy_page(), 'Licence no.: LIC-owner1')
        self.assertNotContains(self.client.get(reverse('pharmacy_discovery')), 'LIC-owner1')
        self.assertNotContains(self.client.get(reverse('search_medicines'), {'q': 'Dolo'}), 'LIC-owner1')
        # Search by licence number does not find the pharmacy (review N26).
        self.assertEqual(self.client.get(reverse('pharmacy_discovery'), {'q': 'LIC-owner1'}).context['total_results'], 0)

    def test_approval_history_still_restricted(self):
        self.assertIsNone(self.pharmacy_page().context['approval_history'])

    def test_not_a_shop_note(self):
        self.assertContains(self.detail(), NOT_A_SHOP_NOTE)
        self.assertContains(self.pharmacy_page(), NOT_A_SHOP_NOTE)
