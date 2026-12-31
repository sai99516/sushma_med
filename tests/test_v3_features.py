"""Tests for the v3 features 1-10, the Android app support and the fill_demo_extras command."""
import datetime
import io
import json
import os
from decimal import Decimal
from unittest import mock

from django.contrib import admin
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from accounts.models import User
from inventory.models import Inventory, StockReport
from inventory.services import import_stock_csv
from medicines.models import Medicine
from pharmacies.models import FavouritePharmacy, Pharmacy
from requests_app.images import compress_prescription
from requests_app.models import AvailabilityRequest, Notification, PrescriptionImage
from requests_app.services import create_availability_inquiry, purge_old_prescriptions, update_delivery_status

SHOP_LAT, SHOP_LNG = Decimal('15.904500'), Decimal('80.467500')
NEAR = {'lat': Decimal('15.920000'), 'lng': Decimal('80.467500')}  # about 1.7 km north
FAR = {'lat': Decimal('16.100000'), 'lng': Decimal('80.467500')}   # about 22 km north


def _user(username, role='CUSTOMER', **extra):
    return User.objects.create_user(username=username, email=f'{username}@t.test', password='x', role=role, **extra)


def _pharmacy(username, name, approved=True, **extra):
    data = dict(
        owner=_user(username, role='PHARMACY'), pharmacy_name=name, registration_number=f'LIC-{username}',
        address='Main Road', city='Bapatla', state='Andhra Pradesh', pincode='522101',
        phone_number='9876543210', latitude=SHOP_LAT, longitude=SHOP_LNG,
        approval_status='APPROVED' if approved else 'PENDING',
    )
    data.update(extra)
    return Pharmacy.objects.create(**data)


def _medicine(name, generic='Paracetamol', strength='650mg', **extra):
    return Medicine.objects.create(medicine_name=name, generic_name=generic, strength=strength, **extra)


def _jpeg(size=(400, 300), exif_orientation=None, fmt='JPEG', name='rx.jpg'):
    img = Image.new('RGB', size, (200, 30, 30))
    buf = io.BytesIO()
    kwargs = {}
    if fmt == 'JPEG':
        exif = Image.Exif()
        exif[0x010F] = 'PhoneMaker'  # camera make: must be removed
        if exif_orientation:
            exif[0x0112] = exif_orientation
        kwargs['exif'] = exif.tobytes()
    img.save(buf, format=fmt, **kwargs)
    return SimpleUploadedFile(name, buf.getvalue(), content_type='image/jpeg')


def _at(hour, minute=0, day=None):
    """An aware 'now' in India time for mock.patch('django.utils.timezone.now')."""
    day = day or datetime.date(2026, 12, 7)
    local = datetime.datetime.combine(day, datetime.time(hour, minute))
    return timezone.make_aware(local).astimezone(datetime.timezone.utc)


class V3Base(TestCase):
    def setUp(self):
        self.pharmacy = _pharmacy('owner1', 'Sri Sai Medicals', delivers=True, delivery_radius_km=5,
                                  opens_at=datetime.time(9), closes_at=datetime.time(21))
        self.dolo = _medicine('Dolo 650')
        self.stock = Inventory.objects.create(pharmacy=self.pharmacy, medicine=self.dolo, quantity=20)
        self.customer = _user('cust1', phone_number='9849011111')
        self.admin = _user('boss', role='ADMIN')

    def search(self, **params):
        return self.client.get(reverse('search_medicines'), {'q': 'Dolo', **params})


# ---------------------------------------------------------------------------
# 1. Delivery badge
# ---------------------------------------------------------------------------

class DeliveryBadgeTests(V3Base):
    def test_badge_on_shop_page_search_and_medicine_page(self):
        badge = 'Home delivery up to 5 km'
        self.assertContains(self.client.get(reverse('pharmacy_detail', args=[self.pharmacy.pk])), badge)
        self.assertContains(self.search(), badge)
        self.assertContains(self.client.get(reverse('medicine_detail', args=[self.dolo.pk])), badge)
        self.assertContains(self.client.get(reverse('pharmacy_discovery')), badge)

    def test_no_badge_when_not_delivering(self):
        Pharmacy.objects.filter(pk=self.pharmacy.pk).update(delivers=False)
        self.assertNotContains(self.search(), 'Home delivery up to')

    def test_owner_form_requires_radius_and_location(self):
        self.client.force_login(self.pharmacy.owner)
        data = {
            'pharmacy_name': self.pharmacy.pharmacy_name, 'address': 'Main Road', 'city': 'Bapatla',
            'state': 'Andhra Pradesh', 'pincode': '522101', 'phone_number': '9876543210',
            'latitude': '15.904500', 'longitude': '80.467500', 'opens_at': '09:00', 'closes_at': '21:00',
            'delivers': 'on', 'delivery_radius_km': '',
        }
        resp = self.client.post(reverse('edit_pharmacy_profile'), data)
        self.assertContains(resp, 'Give a delivery radius in km.')
        data['delivery_radius_km'] = '7'
        resp = self.client.post(reverse('edit_pharmacy_profile'), data)
        self.assertRedirects(resp, reverse('pharmacy_dashboard'))
        self.pharmacy.refresh_from_db()
        self.assertEqual(self.pharmacy.delivery_radius_km, 7)
        self.assertEqual(self.pharmacy.approval_status, 'APPROVED')  # not a sensitive field
        data['latitude'] = data['longitude'] = ''
        resp = self.client.post(reverse('edit_pharmacy_profile'), data)
        self.assertContains(resp, 'Add the map location')


# ---------------------------------------------------------------------------
# 2. Delivery request and delivery statuses
# ---------------------------------------------------------------------------

class DeliveryRequestTests(V3Base):
    def post_request(self, **extra):
        self.client.force_login(self.customer)
        data = {'quantity_requested': 2, 'request_message': ''}
        data.update(extra)
        return self.client.post(reverse('create_request', args=[self.pharmacy.pk, self.dolo.pk]), data)

    def delivery_fields(self, where=NEAR):
        return {'is_delivery': 'on', 'delivery_address': '12 Beach Road, Bapatla', 'delivery_phone': '9849011111',
                'delivery_lat': str(where['lat']), 'delivery_lng': str(where['lng'])}

    def test_form_shows_delivery_only_when_shop_delivers(self):
        self.client.force_login(self.customer)
        url = reverse('create_request', args=[self.pharmacy.pk, self.dolo.pk])
        resp = self.client.get(url)
        self.assertContains(resp, 'id="deliveryBox"')
        self.assertContains(resp, 'value="9849011111"')  # phone prefilled from the profile
        Pharmacy.objects.filter(pk=self.pharmacy.pk).update(delivers=False)
        self.assertNotContains(self.client.get(url), 'id="deliveryBox"')

    def test_delivery_inside_radius_is_saved(self):
        resp = self.post_request(**self.delivery_fields())
        self.assertRedirects(resp, reverse('customer_requests'))
        req = AvailabilityRequest.objects.get()
        self.assertTrue(req.is_delivery)
        self.assertEqual(req.delivery_address, '12 Beach Road, Bapatla')
        self.assertEqual(req.delivery_lat, NEAR['lat'])
        self.assertIn('home-delivery request', Notification.objects.get(user=self.pharmacy.owner).message)

    def test_delivery_outside_radius_is_refused(self):
        self.post_request(**self.delivery_fields(FAR))
        self.assertFalse(AvailabilityRequest.objects.exists())

    def test_delivery_needs_location_address_and_phone(self):
        fields = self.delivery_fields()
        fields.update(delivery_lat='', delivery_address='', delivery_phone='abc')
        resp = self.post_request(**fields)
        self.assertContains(resp, 'so we can check the delivery area')
        self.assertContains(resp, 'Enter the address for delivery.')
        self.assertContains(resp, 'Enter a valid phone number')
        self.assertFalse(AvailabilityRequest.objects.exists())

    def test_service_refuses_shop_without_delivery(self):
        Pharmacy.objects.filter(pk=self.pharmacy.pk).update(delivers=False)
        self.pharmacy.refresh_from_db()
        with self.assertRaisesMessage(ValidationError, 'does not offer home delivery'):
            create_availability_inquiry(self.customer, self.pharmacy, self.dolo, 1,
                                        delivery={'address': 'x', 'phone': '9849011111', **NEAR})

    def test_pickup_request_still_works(self):
        self.assertRedirects(self.post_request(), reverse('customer_requests'))
        self.assertFalse(AvailabilityRequest.objects.get().is_delivery)

    def make_delivery_request(self, status='CONFIRMED'):
        req = create_availability_inquiry(self.customer, self.pharmacy, self.dolo, 2,
                                          delivery={'address': '12 Beach Road', 'phone': '9849011111', **NEAR})
        AvailabilityRequest.objects.filter(pk=req.pk).update(status=status)
        return req

    def test_out_for_delivery_then_delivered(self):
        req = self.make_delivery_request()
        self.client.force_login(self.pharmacy.owner)
        url = reverse('delivery_step', args=[req.pk])
        self.client.post(url, {'status': 'OUT_FOR_DELIVERY'})
        req.refresh_from_db()
        self.assertEqual(req.status, 'OUT_FOR_DELIVERY')
        self.client.post(url, {'status': 'DELIVERED'})
        req.refresh_from_db()
        self.assertEqual(req.status, 'DELIVERED')
        messages = list(Notification.objects.filter(user=self.customer).values_list('message', flat=True))
        self.assertTrue(any('is out for delivery' in m for m in messages))
        self.assertTrue(any('was marked as delivered' in m for m in messages))

    def test_steps_cannot_be_skipped_or_used_for_pickup(self):
        req = self.make_delivery_request(status='PENDING')
        with self.assertRaises(ValidationError):
            update_delivery_status(req.pk, self.pharmacy, 'OUT_FOR_DELIVERY')
        AvailabilityRequest.objects.filter(pk=req.pk).update(status='CONFIRMED')
        with self.assertRaises(ValidationError):
            update_delivery_status(req.pk, self.pharmacy, 'DELIVERED')
        pickup = AvailabilityRequest.objects.create(customer=_user('c2'), pharmacy=self.pharmacy,
                                                    medicine=self.dolo, status='CONFIRMED')
        with self.assertRaisesMessage(ValidationError, 'pickup request'):
            update_delivery_status(pickup.pk, self.pharmacy, 'OUT_FOR_DELIVERY')

    def test_other_owner_cannot_change_delivery(self):
        req = self.make_delivery_request()
        other = _pharmacy('owner2', 'Other Medicals')
        self.client.force_login(other.owner)
        resp = self.client.post(reverse('delivery_step', args=[req.pk]), {'status': 'OUT_FOR_DELIVERY'})
        self.assertEqual(resp.status_code, 404)
        req.refresh_from_db()
        self.assertEqual(req.status, 'CONFIRMED')

    def test_new_statuses_in_lists_tabs_and_details(self):
        req = self.make_delivery_request(status='OUT_FOR_DELIVERY')
        self.client.force_login(self.customer)
        resp = self.client.get(reverse('customer_requests'), {'status': 'OUT_FOR_DELIVERY'})
        self.assertContains(resp, 'Out for Delivery')
        self.assertContains(resp, 'Home delivery')
        self.assertContains(self.client.get(reverse('request_detail', args=[req.pk])), '12 Beach Road')
        self.client.force_login(self.pharmacy.owner)
        resp = self.client.get(reverse('pharmacy_inbox'), {'status': 'OUT_FOR_DELIVERY'})
        self.assertContains(resp, 'Out for delivery (1)')
        self.assertContains(self.client.get(reverse('request_detail', args=[req.pk])), 'Mark delivered')
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(reverse('admin_request_monitor'), {'status': 'OUT_FOR_DELIVERY'}),
                            'Out for Delivery')

    def test_request_detail_hidden_from_others(self):
        req = self.make_delivery_request()
        for user in (_user('stranger'), self.admin):
            self.client.force_login(user)
            self.assertEqual(self.client.get(reverse('request_detail', args=[req.pk])).status_code, 404)

    def test_prescription_note_for_delivery(self):
        rx = _medicine('Azithral 500', generic='Azithromycin', strength='500mg', schedule='H')
        Inventory.objects.create(pharmacy=self.pharmacy, medicine=rx, quantity=5)
        self.client.force_login(self.customer)
        resp = self.client.get(reverse('create_request', args=[self.pharmacy.pk, rx.pk]))
        self.assertContains(resp, 'show the original prescription to the delivery person')
        req = create_availability_inquiry(self.customer, self.pharmacy, rx, 1,
                                          delivery={'address': 'x', 'phone': '9849011111', **NEAR})
        self.client.force_login(self.pharmacy.owner)
        self.assertContains(self.client.get(reverse('respond_request', args=[req.pk])),
                            'check the original prescription at delivery')

    def test_no_sale_note_mentions_pharmacy_delivery(self):
        note = 'Delivery is done by the pharmacy itself (cash on delivery).'
        self.assertContains(self.client.get(reverse('medicine_detail', args=[self.dolo.pk])), note)
        self.assertContains(self.client.get(reverse('pharmacy_detail', args=[self.pharmacy.pk])), note)
        self.assertContains(self.client.get(reverse('home')), 'done by the pharmacy itself')


# ---------------------------------------------------------------------------
# 3 and 4. "Open now" filter and "Closed today"
# ---------------------------------------------------------------------------

class OpenNowTests(V3Base):
    def setUp(self):
        super().setUp()
        self.night = _pharmacy('owner_n', 'Night Medicals', opens_at=datetime.time(20), closes_at=datetime.time(6))
        self.allday = _pharmacy('owner_a', 'Always Medicals', opens_at=datetime.time(0), closes_at=datetime.time(0))
        self.nohours = _pharmacy('owner_x', 'Unknown Hours Medicals')
        for shop in (self.night, self.allday, self.nohours):
            Inventory.objects.create(pharmacy=shop, medicine=self.dolo, quantity=20)

    def names(self, response):
        return {item.pharmacy.pharmacy_name for item in response.context['results']}

    def test_daytime(self):
        with mock.patch('django.utils.timezone.now', return_value=_at(12)):
            self.assertEqual(self.names(self.search(open_now='1')), {'Sri Sai Medicals', 'Always Medicals'})
            self.assertEqual(len(self.names(self.search())), 4)  # filter off: everyone

    def test_night(self):
        with mock.patch('django.utils.timezone.now', return_value=_at(23)):
            self.assertEqual(self.names(self.search(open_now='1')), {'Night Medicals', 'Always Medicals'})
        with mock.patch('django.utils.timezone.now', return_value=_at(3)):
            self.assertEqual(self.names(self.search(open_now='1')), {'Night Medicals', 'Always Medicals'})

    def test_directory_filter(self):
        with mock.patch('django.utils.timezone.now', return_value=_at(12)):
            resp = self.client.get(reverse('pharmacy_discovery'), {'open_now': '1'})
            names = {p.pharmacy_name for p in resp.context['pharmacies']}
        self.assertEqual(names, {'Sri Sai Medicals', 'Always Medicals'})
        self.assertContains(resp, 'id="openNowFilter" checked')

    def test_closed_today_overrides_hours(self):
        with mock.patch('django.utils.timezone.now', return_value=_at(12)):
            Pharmacy.objects.filter(pk=self.allday.pk).update(closed_on=timezone.localdate())
            self.assertEqual(self.names(self.search(open_now='1')), {'Sri Sai Medicals'})
            self.allday.refresh_from_db()
            self.assertFalse(self.allday.is_open_now)
            self.assertContains(self.client.get(reverse('pharmacy_detail', args=[self.allday.pk])), 'Closed today')
        # The next day the switch no longer counts.
        with mock.patch('django.utils.timezone.now', return_value=_at(12, day=datetime.date(2026, 12, 8))):
            self.assertIn('Always Medicals', self.names(self.search(open_now='1')))
            self.assertFalse(self.allday.is_closed_today)

    def test_owner_switch(self):
        self.client.force_login(self.pharmacy.owner)
        self.client.post(reverse('toggle_closed_today'), {'closed': '1'})
        self.pharmacy.refresh_from_db()
        self.assertEqual(self.pharmacy.closed_on, timezone.localdate())
        self.assertContains(self.client.get(reverse('pharmacy_dashboard')), 'Open again today')
        self.client.post(reverse('toggle_closed_today'), {'closed': '0'})
        self.pharmacy.refresh_from_db()
        self.assertIsNone(self.pharmacy.closed_on)

    def test_switch_is_post_only_and_owner_only(self):
        self.client.force_login(self.pharmacy.owner)
        self.assertEqual(self.client.get(reverse('toggle_closed_today')).status_code, 405)
        self.client.force_login(self.customer)
        self.client.post(reverse('toggle_closed_today'), {'closed': '1'})
        self.pharmacy.refresh_from_db()
        self.assertIsNone(self.pharmacy.closed_on)


# ---------------------------------------------------------------------------
# 5. Report wrong stock
# ---------------------------------------------------------------------------

class StockReportTests(V3Base):
    def test_customer_report_notifies_owner_and_admin_sees_it(self):
        self.client.force_login(self.customer)
        self.assertContains(self.search(), reverse('report_stock', args=[self.stock.pk]))
        resp = self.client.post(reverse('report_stock', args=[self.stock.pk]),
                                {'reason': 'NOT_AVAILABLE', 'note': 'They had none at 5 PM'})
        self.assertRedirects(resp, reverse('pharmacy_detail', args=[self.pharmacy.pk]))
        report = StockReport.objects.get()
        self.assertEqual(report.reporter, self.customer)
        note = Notification.objects.get(user=self.pharmacy.owner)
        self.assertIn("reported the stock of 'Dolo 650'", note.message)
        self.assertNotIn('cust1', note.message)  # the owner is not told who reported
        # Second report the same day is refused.
        self.client.post(reverse('report_stock', args=[self.stock.pk]), {'reason': 'OTHER'})
        self.assertEqual(StockReport.objects.count(), 1)

        self.client.force_login(self.admin)
        resp = self.client.get(reverse('admin_stock_reports'))
        self.assertContains(resp, 'They had none at 5 PM')
        self.assertContains(self.client.get(reverse('admin_dashboard')), 'Stock Reports (1)')
        self.client.post(reverse('admin_resolve_stock_report', args=[report.pk]))
        report.refresh_from_db()
        self.assertTrue(report.is_resolved)
        self.assertEqual(report.resolved_by, self.admin)

    def test_only_customers_report_and_only_admins_see_list(self):
        self.assertNotContains(self.search(), 'Report wrong stock')  # anonymous: no link
        self.client.force_login(self.pharmacy.owner)
        self.client.post(reverse('report_stock', args=[self.stock.pk]), {'reason': 'OTHER'})
        self.assertFalse(StockReport.objects.exists())
        resp = self.client.get(reverse('admin_stock_reports'))
        self.assertRedirects(resp, reverse('dashboard'), fetch_redirect_response=False)


# ---------------------------------------------------------------------------
# 6 and 7. Minimum stock and expiry
# ---------------------------------------------------------------------------

class MinimumAndExpiryTests(V3Base):
    def test_below_minimum_on_dashboard_and_list(self):
        Inventory.objects.filter(pk=self.stock.pk).update(min_quantity=25)
        self.client.force_login(self.pharmacy.owner)
        resp = self.client.get(reverse('pharmacy_dashboard'))
        self.assertContains(resp, 'Below your minimum (1)')
        self.assertContains(self.client.get(reverse('inventory_list')), 'Below your minimum (25)')

    def test_edit_form_saves_minimum_and_expiry(self):
        self.client.force_login(self.pharmacy.owner)
        self.client.post(reverse('inventory_edit', args=[self.stock.pk]),
                         {'quantity': 20, 'price': '', 'min_quantity': 5, 'expiry_date': '2030-01-31'})
        self.stock.refresh_from_db()
        self.assertEqual(self.stock.min_quantity, 5)
        self.assertEqual(self.stock.expiry_date, datetime.date(2030, 1, 31))

    def test_csv_upload_keeps_minimum_and_expiry(self):
        Inventory.objects.filter(pk=self.stock.pk).update(min_quantity=5, expiry_date=datetime.date(2030, 1, 1))
        upload = SimpleUploadedFile('s.csv', b'medicine_name,strength,quantity,price\nDolo 650,650mg,3,\n')
        self.assertEqual(import_stock_csv(self.pharmacy, upload)[2], [])
        self.stock.refresh_from_db()
        self.assertEqual((self.stock.quantity, self.stock.min_quantity), (3, 5))
        self.assertEqual(self.stock.expiry_date, datetime.date(2030, 1, 1))

    def test_expired_stock_is_hidden_and_cannot_be_requested(self):
        calpol = _medicine('Calpol 650')
        Inventory.objects.filter(pk=self.stock.pk).update(expiry_date=timezone.localdate() - datetime.timedelta(days=1))
        self.assertEqual(self.search().context['total_results'], 0)
        self.assertEqual(list(self.client.get(reverse('medicine_detail', args=[self.dolo.pk])).context['stock_records']), [])
        self.assertEqual(self.client.get(reverse('pharmacy_detail', args=[self.pharmacy.pk])).context['inventory_items'].paginator.count, 0)
        self.assertEqual(self.client.get(reverse('home')).context['total_in_stock'], 0)
        other = self.client.get(reverse('medicine_detail', args=[calpol.pk])).context['other_brands']
        self.assertEqual(other.get(pk=self.dolo.pk).pharmacy_count, 0)
        self.stock.refresh_from_db()
        with self.assertRaises(ValidationError):
            create_availability_inquiry(self.customer, self.pharmacy, self.dolo, 1)
        self.client.force_login(self.customer)
        self.assertEqual(self.client.get(reverse('report_stock', args=[self.stock.pk])).status_code, 404)

    def test_expiring_today_is_still_shown(self):
        Inventory.objects.filter(pk=self.stock.pk).update(expiry_date=timezone.localdate())
        self.assertEqual(self.search().context['total_results'], 1)

    def test_owner_sees_expired_and_expiring(self):
        today = timezone.localdate()
        Inventory.objects.filter(pk=self.stock.pk).update(expiry_date=today - datetime.timedelta(days=2))
        Inventory.objects.create(pharmacy=self.pharmacy, medicine=_medicine('Calpol 650'), quantity=4,
                                 expiry_date=today + datetime.timedelta(days=10))
        self.client.force_login(self.pharmacy.owner)
        resp = self.client.get(reverse('pharmacy_dashboard'))
        self.assertContains(resp, 'Expired, hidden from customers (1)')
        self.assertContains(resp, 'Expiring in 30 days (1)')
        resp = self.client.get(reverse('inventory_list'))
        self.assertContains(resp, 'js-expired')
        self.assertContains(resp, 'js-expiring')


# ---------------------------------------------------------------------------
# 8 and 9. Favourites and WhatsApp share
# ---------------------------------------------------------------------------

class FavouriteAndShareTests(V3Base):
    def test_toggle_and_dashboard(self):
        self.client.force_login(self.customer)
        url = reverse('toggle_favourite', args=[self.pharmacy.pk])
        self.client.post(url)
        self.assertTrue(FavouritePharmacy.objects.filter(customer=self.customer, pharmacy=self.pharmacy).exists())
        self.assertContains(self.client.get(reverse('pharmacy_detail', args=[self.pharmacy.pk])), 'Saved to favourites')
        dashboard = self.client.get(reverse('customer_dashboard'))
        self.assertContains(dashboard, 'My favourite shops')
        self.assertContains(dashboard, 'Sri Sai Medicals')
        self.client.post(url)
        self.assertFalse(FavouritePharmacy.objects.exists())

    def test_rules(self):
        self.assertEqual(self.client.post(reverse('toggle_favourite', args=[self.pharmacy.pk])).status_code, 302)
        self.assertFalse(FavouritePharmacy.objects.exists())  # anonymous: sent to login
        self.client.force_login(self.customer)
        pending = _pharmacy('owner_p', 'Pending Medicals', approved=False)
        self.assertEqual(self.client.post(reverse('toggle_favourite', args=[pending.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse('toggle_favourite', args=[self.pharmacy.pk])).status_code, 405)

    def test_whatsapp_share_links(self):
        resp = self.client.get(reverse('pharmacy_detail', args=[self.pharmacy.pk]))
        self.assertContains(resp, 'https://wa.me/?text=Sri%20Sai%20Medicals%2C%20Bapatla%20on%20MediFind%3A%20http%3A%2F%2Ftestserver%2Fpharmacies%2F')
        resp = self.client.get(reverse('medicine_detail', args=[self.dolo.pk]), {'lat': '15.9', 'lng': '80.4'})
        self.assertContains(resp, 'https://wa.me/?text=Where%20to%20find%20Dolo%20650')
        self.assertNotContains(resp, 'lat%3D15.9')  # the customer's location is never shared


# ---------------------------------------------------------------------------
# 10. Prescription photo
# ---------------------------------------------------------------------------

class PrescriptionPhotoTests(V3Base):
    def send(self, upload):
        self.client.force_login(self.customer)
        return self.client.post(reverse('create_request', args=[self.pharmacy.pk, self.dolo.pk]),
                                {'quantity_requested': 1, 'prescription': upload})

    def test_photo_is_compressed_stripped_and_turned_upright(self):
        self.send(_jpeg(size=(3000, 2000), exif_orientation=6))  # 6 = rotate 90 degrees
        photo = PrescriptionImage.objects.get()
        img = Image.open(io.BytesIO(bytes(photo.image)))
        self.assertEqual(img.format, 'JPEG')
        self.assertEqual(img.height, 1600)  # upright (portrait) and at most 1600 px
        self.assertIn(img.width, (1066, 1067))
        self.assertEqual(dict(img.getexif()), {})  # no camera / GPS data left
        self.assertEqual(photo.size_bytes, len(bytes(photo.image)))

    def test_png_with_transparency(self):
        img = Image.new('RGBA', (100, 100), (0, 0, 0, 0))
        buf = io.BytesIO()
        img.save(buf, format='PNG')
        data, w, h = compress_prescription(SimpleUploadedFile('rx.png', buf.getvalue()))
        self.assertEqual((w, h), (100, 100))
        self.assertEqual(Image.open(io.BytesIO(data)).format, 'JPEG')

    def test_bad_files_are_refused(self):
        big = SimpleUploadedFile('big.jpg', b'\xff' * (8 * 1024 * 1024 + 1))
        for upload, message in (
            (big, 'larger than 8 MB'),
            (SimpleUploadedFile('rx.jpg', b'not an image'), 'could not be read'),
            (_jpeg(fmt='GIF', name='rx.jpg'), 'must be a JPG or PNG'),
            (_jpeg(name='rx.gif'), 'must be a JPG or PNG'),
        ):
            with self.subTest(message=message):
                self.assertContains(self.send(upload), message)
        self.assertFalse(AvailabilityRequest.objects.exists())

    def test_only_customer_and_owner_can_view(self):
        self.send(_jpeg())
        req = AvailabilityRequest.objects.get()
        url = reverse('prescription_image', args=[req.pk])
        resp = self.client.get(url)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp['Content-Type'], 'image/jpeg')
        self.assertEqual(resp['Cache-Control'], 'private, no-store')
        self.client.force_login(self.pharmacy.owner)
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertContains(self.client.get(reverse('respond_request', args=[req.pk])), url)
        for user in (_user('stranger'), self.admin, _pharmacy('owner2', 'Other').owner):
            self.client.force_login(user)
            self.assertEqual(self.client.get(url).status_code, 404)
        self.client.logout()
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_not_in_django_admin(self):
        self.assertNotIn(PrescriptionImage, admin.site._registry)
        excluded = admin.site._registry[AvailabilityRequest].exclude
        self.assertIn('delivery_address', excluded)
        self.assertIn('delivery_phone', excluded)

    def test_old_photos_of_closed_requests_are_purged(self):
        self.send(_jpeg())
        req = AvailabilityRequest.objects.get()
        old = timezone.now() - datetime.timedelta(days=31)
        AvailabilityRequest.objects.filter(pk=req.pk).update(updated_at=old)
        self.assertEqual(purge_old_prescriptions(), 0)  # still PENDING: kept
        AvailabilityRequest.objects.filter(pk=req.pk).update(status='UNAVAILABLE', updated_at=old)
        self.assertEqual(purge_old_prescriptions(), 1)
        self.assertFalse(PrescriptionImage.objects.exists())
        self.assertTrue(AvailabilityRequest.objects.filter(pk=req.pk).exists())  # the request stays


# ---------------------------------------------------------------------------
# Android app: manifest and assetlinks.json
# ---------------------------------------------------------------------------

FP = ':'.join(['AB'] * 32)


class AndroidAppTests(TestCase):
    def test_manifest_has_pwabuilder_fields(self):
        data = json.loads(self.client.get(reverse('manifest')).content)
        for key in ('id', 'lang', 'dir', 'orientation', 'categories', 'shortcuts', 'display_override'):
            self.assertIn(key, data)
        self.assertFalse(data['prefer_related_applications'])
        self.assertEqual({s['form_factor'] for s in data['screenshots']}, {'narrow', 'wide'})
        maskable = {i['sizes'] for i in data['icons'] if i['purpose'] == 'maskable'}
        self.assertEqual(maskable, {'192x192', '512x512'})
        for entry in data['icons'] + data['screenshots']:
            path = entry['src'].replace('/static/', 'static/', 1)
            with Image.open(path) as img:
                self.assertEqual('x'.join(map(str, img.size)), entry['sizes'], path)

    @override_settings(ANDROID_SHA256_FINGERPRINTS=[])
    def test_assetlinks_empty_without_fingerprint(self):
        resp = self.client.get('/.well-known/assetlinks.json')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp['Content-Type'], 'application/json')
        self.assertEqual(json.loads(resp.content), [])

    @override_settings(ANDROID_PACKAGE_NAME='app.medifind.twa', ANDROID_SHA256_FINGERPRINTS=[FP, 'not-a-fingerprint'])
    def test_assetlinks_lists_package_and_valid_fingerprints(self):
        data = json.loads(self.client.get('/.well-known/assetlinks.json').content)
        self.assertEqual(data, [{
            'relation': ['delegate_permission/common.handle_all_urls'],
            'target': {'namespace': 'android_app', 'package_name': 'app.medifind.twa',
                       'sha256_cert_fingerprints': [FP]},
        }])


# ---------------------------------------------------------------------------
# fill_demo_extras
# ---------------------------------------------------------------------------

@override_settings(DEBUG=True)
class FillDemoExtrasTests(TestCase):
    def setUp(self):
        self.demo = _pharmacy('clocktower_owner', '[DEMO] Clock Tower Medicals', registration_number='DEMO-AP-BPT-101')
        self.other_demo = _pharmacy('karlapalem_owner', '[DEMO] Karlapalem Village Medicals', registration_number='DEMO-AP-KLP-105')
        self.real = _pharmacy('real_owner', 'Real Medicals', registration_number='DEMO-AP-BPT-102')
        self.rows = []
        for i in range(8):
            med = _medicine(f'Med {i}', strength=f'{i}mg')
            self.rows.append(Inventory.objects.create(pharmacy=self.demo, medicine=med, quantity=3))
            Inventory.objects.create(pharmacy=self.real, medicine=med, quantity=3)
        self.dolo = _medicine('Dolo 650', strength='650mg')
        self.dolo_row = Inventory.objects.create(pharmacy=self.demo, medicine=self.dolo, quantity=9)

    def run_command(self, *args):
        out = io.StringIO()
        call_command('fill_demo_extras', *args, stdout=out)
        return out.getvalue()

    def test_fills_only_demo_shops_and_empty_fields(self):
        Inventory.objects.filter(pk=self.rows[0].pk).update(min_quantity=1)
        before = dict(Inventory.objects.values_list('pk', 'updated_at'))
        self.run_command()
        self.demo.refresh_from_db()
        self.assertTrue(self.demo.delivers)
        self.assertEqual(self.demo.delivery_radius_km, 5)
        self.other_demo.refresh_from_db()
        self.assertFalse(self.other_demo.delivers)  # not in the delivery list
        self.real.refresh_from_db()
        self.assertFalse(self.real.delivers)  # not a [DEMO] shop
        self.assertFalse(Inventory.objects.filter(pharmacy=self.real, expiry_date__isnull=False).exists())
        self.assertFalse(Inventory.objects.filter(pharmacy=self.demo, expiry_date__isnull=True).exists())
        self.assertEqual(Inventory.objects.get(pk=self.rows[0].pk).min_quantity, 1)  # owner's value kept
        self.assertEqual(dict(Inventory.objects.values_list('pk', 'updated_at')), before)  # freshness untouched
        self.assertEqual(Inventory.objects.filter(pharmacy=self.demo).exclude(quantity__in=(3, 9)).count(), 0)
        # Showcase shop: 1 expired, 2 expiring soon, 2 below minimum; story medicines never expired.
        demo_rows = Inventory.objects.filter(pharmacy=self.demo)
        showcase = {r.medicine.medicine_name: r for r in demo_rows.select_related('medicine')}
        self.assertTrue(showcase['Med 0'].is_expired)
        self.assertTrue(showcase['Med 1'].expires_soon and showcase['Med 2'].expires_soon)
        self.assertTrue(showcase['Med 3'].is_below_minimum and showcase['Med 4'].is_below_minimum)
        self.assertFalse(Inventory.objects.get(pk=self.dolo_row.pk).is_expired)

    def test_idempotent_and_dry_run(self):
        out = self.run_command('--dry-run')
        self.assertIn('[DRY RUN]', out)
        self.assertFalse(Inventory.objects.filter(expiry_date__isnull=False).exists())
        self.run_command()
        snapshot = list(Inventory.objects.order_by('pk').values_list('min_quantity', 'expiry_date'))
        out = self.run_command()
        self.assertIn('delivery for 0 of 2', out)
        self.assertEqual(list(Inventory.objects.order_by('pk').values_list('min_quantity', 'expiry_date')), snapshot)
        self.assertEqual(Inventory.objects.count(), 17)  # nothing deleted

    def test_owner_cleared_delivery_is_kept(self):
        Pharmacy.objects.filter(pk=self.demo.pk).update(delivers=False, delivery_radius_km=2)
        self.run_command()
        self.demo.refresh_from_db()
        self.assertEqual((self.demo.delivers, self.demo.delivery_radius_km), (False, 2))

    @override_settings(DEBUG=False)
    def test_refuses_production_without_demo_seed(self):
        with mock.patch.dict(os.environ, {'DEMO_SEED': ''}):
            with self.assertRaises(CommandError):
                self.run_command()
        with mock.patch.dict(os.environ, {'DEMO_SEED': 'True'}):
            self.assertIn('[OK] filled', self.run_command())
