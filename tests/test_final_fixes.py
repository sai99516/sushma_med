"""Tests for the final fixes before the project report (wrong text, dashboard numbers, password reset)."""
from django.conf import settings
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import User
from medicines.models import Medicine
from pharmacies.models import Pharmacy
from requests_app.models import AvailabilityRequest


class FinalFixesBase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.customer = User.objects.create_user('final_cust', 'final_cust@t.test', 'x', role='CUSTOMER')
        cls.admin = User.objects.create_user('final_admin', 'final_admin@t.test', 'x', role='ADMIN')
        owner = User.objects.create_user('final_owner', 'final_owner@t.test', 'x', role='PHARMACY')
        cls.pharmacy = Pharmacy.objects.create(
            owner=owner, pharmacy_name='Final Medicals', registration_number='FINAL-1', address='Main Road',
            city='Bapatla', state='Andhra Pradesh', pincode='522101', phone_number='9876543210',
            approval_status='APPROVED')
        cls.medicine = Medicine.objects.create(medicine_name='Dolo 650', generic_name='Paracetamol', strength='650mg')

    def make_request(self, status, **extra):
        return AvailabilityRequest.objects.create(
            customer=self.customer, pharmacy=self.pharmacy, medicine=self.medicine, quantity_requested=2,
            available_quantity=1 if status == 'PARTIAL' else None, status=status, **extra)


class WrongTextTests(FinalFixesBase):
    @override_settings(CONTACT_EMAIL='')
    def test_privacy_page_without_contact_email(self):
        response = self.client.get(reverse('privacy'))
        self.assertNotContains(response, 'TODO')
        self.assertNotContains(response, 'Contact</h2>')
        self.assertNotContains(response, 'mailto:')

    @override_settings(CONTACT_EMAIL='privacy@example.com')
    def test_privacy_page_with_contact_email(self):
        response = self.client.get(reverse('privacy'))
        self.assertContains(response, 'Contact</h2>')
        self.assertContains(response, 'href="mailto:privacy@example.com"')

    def test_customer_dashboard_shows_the_real_distances(self):
        self.client.force_login(self.customer)
        response = self.client.get(reverse('customer_dashboard'))
        choices = settings.DISTANCE_CHOICES_KM
        self.assertContains(response, f'within {choices[0]}–{choices[-1]} km')
        self.assertNotContains(response, '50 km')

    def test_home_page_schedule_and_footer(self):
        response = self.client.get(reverse('home'))
        self.assertContains(response, 'Schedule H &amp; H1 Medicines')
        self.assertNotContains(response, '&amp; X')
        self.assertContains(response, 'Leaflet / PostgreSQL')
        self.assertNotContains(response, 'SQLite')

    def test_only_pending_requests_say_no_response_yet(self):
        self.client.force_login(self.admin)
        for status in AvailabilityRequest.ALL_STATUSES:
            with self.subTest(status=status):
                self.make_request(status)
                response = self.client.get(reverse('admin_request_monitor'), {'status': status})
                self.assertEqual(len(response.context['requests']), 1)
                if status == 'PENDING':
                    self.assertContains(response, 'No response yet')
                else:
                    self.assertNotContains(response, 'No response yet')


class DashboardTotalsTests(FinalFixesBase):
    """One request in each of the 7 states: the parts must add up to the total."""

    def setUp(self):
        for status in AvailabilityRequest.ALL_STATUSES:
            self.make_request(status)

    def test_admin_dashboard_adds_up(self):
        self.client.force_login(self.admin)
        response = self.client.get(reverse('admin_dashboard'))
        ctx = response.context
        self.assertEqual((ctx['active_requests'], ctx['completed_requests'], ctx['cancelled_requests']), (1, 5, 1))
        self.assertEqual(ctx['total_requests'], 7)
        self.assertContains(response, '1 cancelled, 7 in total')

    def test_customer_dashboard_adds_up(self):
        self.client.force_login(self.customer)
        response = self.client.get(reverse('customer_dashboard'))
        parts = ('pending', 'confirmed', 'partial', 'unavailable', 'cancelled', 'out_for_delivery', 'delivered')
        counts = [response.context[f'{part}_requests'] for part in parts]
        self.assertEqual(counts, [1] * 7)
        self.assertEqual(sum(counts), response.context['total_requests'])
        text = ' '.join(response.content.decode().split())
        self.assertIn('1 partly available, 1 out for delivery, 1 delivered, 1 cancelled', text)
