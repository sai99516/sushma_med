"""Login safety: Django admin uses the normal login page; one person cannot block everybody."""
import os
import subprocess
import sys

from django.conf import settings
from django.core.cache import cache
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from accounts.models import User


class LoginSafetyBase(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.admin = User.objects.create_superuser('safe_admin', 'safe_admin@t.test', 'RightPass123!', role='ADMIN')
        self.customer = User.objects.create_user('safe_cust', 'safe_cust@t.test', 'RightPass123!', role='CUSTOMER')

    def login(self, username, password, url=None, **extra):
        return self.client.post(url or reverse('login'), {'username': username, 'password': password}, **extra)


class AdminLoginTests(LoginSafetyBase):
    def login_url_from_admin(self):
        response = self.client.get('/admin/', follow=True)
        self.assertEqual(response.request['PATH_INFO'], reverse('login'))
        return response.redirect_chain[-1][0]

    def test_wrong_passwords_from_admin_are_limited(self):
        url = self.login_url_from_admin()
        for _ in range(5):
            self.assertEqual(self.login('safe_admin', 'wrong', url).status_code, 200)
        self.assertEqual(self.login('safe_admin', 'RightPass123!', url).status_code, 429)

    def test_admin_login_address_never_checks_a_password(self):
        response = self.login('safe_admin', 'RightPass123!', '/admin/login/')
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response['Location'].startswith(reverse('login')))
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_admin_reaches_django_admin(self):
        response = self.client.post(self.login_url_from_admin(),
                                    {'username': 'safe_admin', 'password': 'RightPass123!'}, follow=True)
        self.assertEqual(response.request['PATH_INFO'], '/admin/')
        self.assertContains(response, 'Site administration')

    def test_customer_does_not_reach_django_admin(self):
        self.client.force_login(self.customer)
        response = self.client.get('/admin/', follow=True)
        self.assertEqual(response.request['PATH_INFO'], reverse('customer_dashboard'))
        self.assertNotContains(response, 'Site administration')


@override_settings(TRUSTED_PROXY_COUNT=1, LOGIN_RATE_LIMIT_IP_ATTEMPTS=0)
class SharedProxyAddressTests(LoginSafetyBase):
    """Online: the address that arrives may be a proxy shared by all visitors."""
    PROXY = {'HTTP_X_FORWARDED_FOR': '198.51.100.7', 'REMOTE_ADDR': '10.0.0.1'}

    def test_one_person_cannot_block_everybody(self):
        for i in range(40):
            self.login(f'name{i}', 'wrong', **self.PROXY)
        self.assertEqual(self.login('safe_cust', 'RightPass123!', **self.PROXY).status_code, 302)

    def test_one_account_is_still_limited(self):
        for _ in range(5):
            self.login('safe_cust', 'wrong', **self.PROXY)
        self.assertEqual(self.login('safe_cust', 'RightPass123!', **self.PROXY).status_code, 429)
        self.assertEqual(self.login('safe_admin', 'RightPass123!', **self.PROXY).status_code, 302)

    def test_faked_address_does_not_avoid_the_limit(self):
        for i in range(5):  # a visitor can add entries on the left, the proxy adds the last one
            self.login('safe_cust', 'wrong', HTTP_X_FORWARDED_FOR=f'203.0.113.{i}, 198.51.100.7',
                       HTTP_CF_CONNECTING_IP=f'203.0.113.{i}')
        self.assertEqual(self.login('safe_cust', 'RightPass123!', **self.PROXY).status_code, 429)


class AddressLimitDefaultTests(SimpleTestCase):
    def limit(self, **env):
        clean = {k: v for k, v in os.environ.items() if k not in ('TRUSTED_PROXY_COUNT', 'LOGIN_RATE_LIMIT_IP_ATTEMPTS')}
        code = 'from config import settings; print(settings.LOGIN_RATE_LIMIT_IP_ATTEMPTS)'
        return subprocess.run([sys.executable, '-c', code], cwd=settings.BASE_DIR, check=True, text=True,
                              capture_output=True, env={**clean, 'DEBUG': 'True', **env}).stdout.strip()

    def test_off_behind_a_proxy_and_on_locally(self):
        self.assertEqual(self.limit(TRUSTED_PROXY_COUNT='1'), '0')
        self.assertEqual(self.limit(TRUSTED_PROXY_COUNT='0'), '20')
        self.assertEqual(self.limit(TRUSTED_PROXY_COUNT='1', LOGIN_RATE_LIMIT_IP_ATTEMPTS='50'), '50')
