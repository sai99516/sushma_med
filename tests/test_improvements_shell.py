"""
App shell improvements: Items 6, 7, 9, 10, 31, 32.
"""
import json
from datetime import time

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from medicines.models import Medicine
from pharmacies.models import Pharmacy
from requests_app.models import AvailabilityRequest, Notification, StockAlert

User = get_user_model()

BANNER_TEXT = "MediFind does not sell medicines."


class ManifestTests(TestCase):
    """Item 7: install as an app."""

    def test_manifest_is_json_with_icons(self):
        response = self.client.get(reverse('manifest'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'application/manifest+json')
        data = json.loads(response.content)
        self.assertEqual(data['name'], 'MediFind')
        self.assertEqual(data['short_name'], 'MediFind')
        self.assertEqual(data['start_url'], '/')
        self.assertEqual(data['scope'], '/')
        self.assertEqual(data['display'], 'standalone')
        self.assertEqual(data['theme_color'], '#102A43')
        self.assertEqual(data['background_color'], '#F8FAFC')
        sizes = {icon['sizes'] for icon in data['icons']}
        self.assertIn('192x192', sizes)
        self.assertIn('512x512', sizes)
        self.assertTrue(any(icon['purpose'] == 'maskable' for icon in data['icons']))

    def test_manifest_icons_exist(self):
        data = json.loads(self.client.get(reverse('manifest')).content)
        for icon in data['icons']:
            self.assertEqual(self.client.get(icon['src']).status_code, 200, icon['src'])

    def test_base_links_manifest_and_theme_color(self):
        response = self.client.get(reverse('home'))
        self.assertContains(response, '<link rel="manifest" href="/manifest.webmanifest">', html=False)
        self.assertContains(response, '<meta name="theme-color" content="#102A43">', html=False)
        self.assertContains(response, 'apple-mobile-web-app-capable')


class ServiceWorkerTests(TestCase):
    """Item 9: weak internet."""

    def setUp(self):
        self.response = self.client.get('/sw.js')

    def test_headers(self):
        self.assertEqual(self.response.status_code, 200)
        self.assertEqual(self.response['Content-Type'], 'application/javascript')
        self.assertEqual(self.response['Service-Worker-Allowed'], '/')
        self.assertIn('no-cache', self.response['Cache-Control'])

    def test_content(self):
        body = self.response.content.decode()
        self.assertIn("var OFFLINE_URL = '/offline/'", body)
        self.assertIn('medifind-v1', body)
        self.assertIn('/static/css/styles.css', body)
        self.assertIn('/static/js/app.js', body)
        # Navigations go to the network only; the only cache.put is in the static branch.
        self.assertIn('NAVIGATION_NETWORK_ONLY', body)
        self.assertIn("request.method !== 'GET'", body)
        self.assertEqual(body.count('cache.put('), 1)
        nav_branch = body.split('NAVIGATION_NETWORK_ONLY')[1].split('STATIC_CACHE_FIRST')[0]
        self.assertNotIn('cache.put', nav_branch)

    def test_offline_page_anonymous(self):
        response = self.client.get(reverse('offline'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'You are offline')
        self.assertContains(response, 'Retry')

    def test_offline_page_has_no_user_data(self):
        User.objects.create_user('offline_user', 'o@example.com', 'pass12345!')
        self.client.login(username='offline_user', password='pass12345!')
        response = self.client.get(reverse('offline'))
        self.assertNotContains(response, 'offline_user')

    def test_app_js_loaded_and_chartjs_block(self):
        response = self.client.get(reverse('home'))
        self.assertContains(response, '/static/js/app.js')
        self.assertNotContains(response, 'chart.umd.min.js')  # item 9: only dashboards load Chart.js
        self.assertContains(response, 'rel="preconnect" href="https://unpkg.com"')

    def test_app_js_static_file(self):
        response = self.client.get('/static/js/app.js')
        self.assertEqual(response.status_code, 200)
        body = b''.join(response.streaming_content).decode()
        self.assertIn("register('/sw.js'", body)
        self.assertNotIn('console.error', body)


class ShellTextTests(TestCase):
    """Items 10, 32, 31 (links)."""

    def test_banner_and_footer_text(self):
        response = self.client.get(reverse('home'))
        content = response.content.decode()
        self.assertGreaterEqual(content.count(BANNER_TEXT), 2)  # banner + footer (+ home hero)
        self.assertIn('pharmacy-reported stock', content)

    def test_large_text_button(self):
        response = self.client.get(reverse('home'))
        self.assertContains(response, 'js-text-size-toggle')
        self.assertContains(response, 'aria-label="Larger text"')
        self.assertContains(response, 'aria-pressed="false"')
        self.assertContains(response, 'medifind-text-size')

    def test_privacy_page_and_footer_link(self):
        response = self.client.get(reverse('privacy'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'not stored')
        self.assertContains(response, 'academic demo')
        home = self.client.get(reverse('home'))
        self.assertContains(home, f'href="{reverse("privacy")}"')


class DeleteAccountTests(TestCase):
    """Item 31: customers can delete their own account."""

    password = 'Secret-pass-123'

    def setUp(self):
        self.customer = User.objects.create_user(
            'del_customer', 'del@example.com', self.password, role='CUSTOMER')
        self.owner = User.objects.create_user(
            'del_owner', 'owner@example.com', self.password, role='PHARMACY')
        self.pharmacy = Pharmacy.objects.create(
            owner=self.owner, pharmacy_name='Test Pharmacy', registration_number='REG-DEL-1',
            address='Main Road', city='Bapatla', state='Andhra Pradesh', pincode='522101',
            phone_number='9876543210', opens_at=time(8), closes_at=time(22),
        )
        self.medicine = Medicine.objects.create(
            medicine_name='Dolo', generic_name='Paracetamol', strength='650mg',
            dosage_form='Tablet', category='Antipyretic',
        )
        self.req = AvailabilityRequest.objects.create(
            customer=self.customer, pharmacy=self.pharmacy, medicine=self.medicine, quantity_requested=1)
        Notification.objects.create(user=self.customer, message='m')
        StockAlert.objects.create(customer=self.customer, medicine=self.medicine)
        self.url = reverse('delete_account')

    def test_profile_shows_delete_link_for_customer(self):
        self.client.login(username='del_customer', password=self.password)
        response = self.client.get(reverse('profile'))
        self.assertContains(response, self.url)

    def test_profile_shows_note_for_pharmacy_owner(self):
        self.client.login(username='del_owner', password=self.password)
        response = self.client.get(reverse('profile'))
        self.assertNotContains(response, self.url)
        self.assertContains(response, 'To close a pharmacy account, contact the admin')

    def test_login_required(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('login'), response['Location'])

    def test_get_shows_form_and_deletes_nothing(self):
        self.client.login(username='del_customer', password=self.password)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'name="password"')
        self.assertContains(response, 'csrfmiddlewaretoken')
        self.assertTrue(User.objects.filter(pk=self.customer.pk).exists())

    def test_wrong_password_keeps_user(self):
        self.client.login(username='del_customer', password=self.password)
        response = self.client.post(self.url, {'password': 'wrong'})
        self.assertEqual(response.status_code, 400)
        self.assertContains(response, 'Wrong password', status_code=400)
        self.assertTrue(User.objects.filter(pk=self.customer.pk).exists())
        self.assertEqual(AvailabilityRequest.objects.count(), 1)

    def test_right_password_deletes_user_and_data(self):
        self.client.login(username='del_customer', password=self.password)
        response = self.client.post(self.url, {'password': self.password}, follow=True)
        self.assertRedirects(response, reverse('home'))
        self.assertContains(response, 'Your account and your data were deleted.')
        self.assertFalse(User.objects.filter(pk=self.customer.pk).exists())
        self.assertEqual(AvailabilityRequest.objects.filter(pk=self.req.pk).count(), 0)
        self.assertEqual(Notification.objects.filter(user_id=self.customer.pk).count(), 0)
        self.assertEqual(StockAlert.objects.filter(customer_id=self.customer.pk).count(), 0)
        self.assertFalse(response.wsgi_request.user.is_authenticated)
        # The pharmacy is not touched.
        self.assertTrue(Pharmacy.objects.filter(pk=self.pharmacy.pk).exists())

    def test_pharmacy_owner_cannot_delete(self):
        self.client.login(username='del_owner', password=self.password)
        response = self.client.post(self.url, {'password': self.password})
        self.assertRedirects(response, reverse('profile'), fetch_redirect_response=False)
        self.assertTrue(User.objects.filter(pk=self.owner.pk).exists())

    def test_admin_cannot_delete(self):
        User.objects.create_user('del_admin', 'a@example.com', self.password, role='ADMIN')
        self.client.login(username='del_admin', password=self.password)
        response = self.client.post(self.url, {'password': self.password})
        self.assertEqual(response.status_code, 302)
        self.assertTrue(User.objects.filter(username='del_admin').exists())
