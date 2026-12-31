"""Tests for the final fixes before the project report (wrong text, dashboard numbers, password reset)."""
import io
import re
from unittest import mock

from django.conf import settings
from django.core import mail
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

    def test_owner_inbox_uses_the_same_words(self):
        self.client.force_login(self.pharmacy.owner)
        for status in AvailabilityRequest.ALL_STATUSES:
            with self.subTest(status=status):
                self.make_request(status)
                response = self.client.get(reverse('pharmacy_inbox'), {'status': status})
                self.assertEqual(len(response.context['requests']), 1)
                self.assertNotContains(response, 'Not answered yet')
                if status == 'PENDING':
                    self.assertContains(response, 'No response yet')
                else:
                    self.assertContains(response, 'No message')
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


SMTP = 'django.core.mail.backends.smtp.EmailBackend'
CONSOLE = 'django.core.mail.backends.console.EmailBackend'


class PasswordResetTests(FinalFixesBase):
    MESSAGE = 'Password reset by email is not available on this demo site. Please contact the administrator.'

    def assert_reset_is_off(self):
        # Nothing may be sent: the test fails if the view reaches the sending code.
        with mock.patch('django.contrib.auth.forms.PasswordResetForm.save') as save:
            for response in (self.client.get(reverse('password_reset')),
                             self.client.post(reverse('password_reset'), {'email': self.customer.email})):
                self.assertContains(response, self.MESSAGE)
                self.assertNotContains(response, 'name="email"')
                self.assertNotContains(response, '<form method="POST">')
        save.assert_not_called()

    @override_settings(DEBUG=False, EMAIL_BACKEND=CONSOLE)
    def test_off_online_without_email_settings(self):
        self.assert_reset_is_off()

    @override_settings(DEBUG=False, EMAIL_BACKEND=SMTP, EMAIL_HOST='')
    def test_off_with_smtp_but_no_host(self):
        self.assert_reset_is_off()

    @override_settings(DEBUG=False, EMAIL_BACKEND=SMTP, EMAIL_HOST='smtp.example.com')
    def test_form_is_shown_with_smtp_host(self):
        response = self.client.get(reverse('password_reset'))
        self.assertContains(response, 'name="email"')
        self.assertNotContains(response, self.MESSAGE)

    @override_settings(DEBUG=True, EMAIL_BACKEND=CONSOLE)
    def test_local_console_still_prints_the_email(self):
        with mock.patch('sys.stdout', new_callable=io.StringIO) as out:
            response = self.client.post(reverse('password_reset'), {'email': self.customer.email})
        self.assertRedirects(response, reverse('password_reset_done'))
        self.assertIn('/accounts/password-reset-confirm/', out.getvalue())

    def test_on_the_old_flow_still_works(self):
        # The test runner uses an in-memory mailbox, which counts as "email is set up".
        response = self.client.post(reverse('password_reset'), {'email': self.customer.email})
        self.assertRedirects(response, reverse('password_reset_done'))
        self.assertEqual(len(mail.outbox), 1)
        link = re.search(r'/accounts/password-reset-confirm/\S+/', mail.outbox[0].body).group()
        response = self.client.get(link, follow=True)
        self.client.post(response.redirect_chain[-1][0],
                         {'new_password1': 'N3w!Passw0rd#x', 'new_password2': 'N3w!Passw0rd#x'})
        self.customer.refresh_from_db()
        self.assertTrue(self.customer.check_password('N3w!Passw0rd#x'))

    def test_render_blueprint_has_no_email_settings(self):
        text = (settings.BASE_DIR / 'render.yaml').read_text()
        self.assertNotIn('EMAIL_HOST', text)
        self.assertNotIn('EMAIL_BACKEND', text)
        self.assertIn('- key: CONTACT_EMAIL\n        sync: false', text)
