"""Prescription photos: size limit, memory, the 30-day rule and the demo shop warning."""
import datetime
import io
import struct
from unittest import mock

from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone
from PIL import Image, ImageFile

from requests_app.images import compress_prescription
from requests_app.models import AvailabilityRequest, PrescriptionImage
from tests.test_v3_features import V3Base, _jpeg

MB = 1024 * 1024


def _upload(size, fmt='JPEG', mode='RGB', color=(200, 200, 200), **options):
    buf = io.BytesIO()
    Image.new(mode, size, color).save(buf, format=fmt, **options)
    return SimpleUploadedFile('rx.png' if fmt == 'PNG' else 'rx.jpg', buf.getvalue())


def _one_scan_per_colour_jpeg(width, height):
    """A valid small JPEG with 3 scans: the decoder must keep all of it in memory."""
    def segment(marker, body):
        return bytes([0xFF, marker]) + struct.pack('>H', len(body) + 2) + body
    data = b'\xff\xd8' + segment(0xDB, b'\0' + b'\x10' * 64)
    data += segment(0xC0, struct.pack('>BHHB', 8, height, width, 3) + b''.join(bytes([c, 0x11, 0]) for c in (1, 2, 3)))
    for table in (0x00, 0x10):
        data += segment(0xC4, bytes([table, 1] + [0] * 16))
    blocks = ((width + 7) // 8) * ((height + 7) // 8)
    for c in (1, 2, 3):
        data += segment(0xDA, bytes([1, c, 0, 0, 63, 0])) + b'\0' * ((blocks * 2 + 7) // 8)
    return SimpleUploadedFile('rx.jpg', data + b'\xff\xd9')


class PhotoBase(V3Base):
    def setUp(self):
        super().setUp()
        self.url = reverse('create_request', args=[self.pharmacy.pk, self.dolo.pk])
        self.client.force_login(self.customer)

    def send(self, upload, **extra):
        return self.client.post(self.url, {'quantity_requested': 1, 'prescription': upload, **extra})


class PhotoSizeLimitTests(PhotoBase):
    def test_form_says_8_mb(self):
        response = self.client.get(self.url)
        self.assertContains(response, 'up to 8 MB')
        self.assertNotContains(response, '2 MB')

    def test_photo_of_exactly_8_mb_is_accepted(self):
        data = _jpeg().read()
        self.send(SimpleUploadedFile('rx.jpg', data + b'\0' * (8 * MB - len(data))))
        self.assertEqual(PrescriptionImage.objects.count(), 1)

    def test_refused_photo_keeps_the_other_fields(self):
        fields = {
            'quantity_requested': 7, 'request_message': 'Pickup at 6 PM', 'is_delivery': 'on',
            'delivery_address': '4 Temple Street', 'delivery_phone': '+91 9849022222',
            'delivery_lat': '15.920000', 'delivery_lng': '80.467500',
        }
        for upload, message in (
            (SimpleUploadedFile('rx.jpg', b'\xff' * (8 * MB + 1)), 'larger than 8 MB'),
            (SimpleUploadedFile('rx.pdf', b'%PDF-1.4'), 'must be a JPG or PNG file'),
        ):
            with self.subTest(message=message):
                response = self.send(upload, **fields)
                self.assertContains(response, message)
                self.assertContains(response, 'value="7"')
                self.assertContains(response, 'Pickup at 6 PM')
                self.assertContains(response, '4 Temple Street')
                self.assertContains(response, '+91 9849022222')
                self.assertContains(response, 'value="15.920000"')
                self.assertTrue(response.context['extra_form']['is_delivery'].value())
        self.assertFalse(AvailabilityRequest.objects.exists())


class PhotoMemoryTests(PhotoBase):
    """Peak memory was measured by hand; here: what is refused from the header, and the reduced loading."""

    def loaded_sizes(self, upload):
        """Compresses the upload; returns (result, sizes in which picture files were really decoded)."""
        sizes = []
        original = ImageFile.ImageFile.load

        def load(img):
            if img.tile:
                sizes.append(img.size)
            return original(img)
        with mock.patch.object(ImageFile.ImageFile, 'load', load):
            return compress_prescription(upload), sizes

    def test_phone_photos_are_accepted_and_loaded_in_reduced_size(self):
        for size, loaded in (((4032, 3024), (4032, 3024)), ((8000, 6000), (4000, 3000)), ((8160, 6144), (4080, 3072))):
            with self.subTest(size=size):
                (_, width, height), sizes = self.loaded_sizes(_upload(size))
                self.assertEqual(sizes, [loaded])
                self.assertEqual((width, height), (1600, round(1600 * size[1] / size[0])))

    def test_too_many_pixels_are_refused_before_loading(self):
        big = (8000, 5000)
        for name, upload, limit in (
            ('png', _upload(big, 'PNG'), 16),
            ('progressive', _upload(big, progressive=True), 16),
            ('cmyk', _upload(big, mode='CMYK', color=(0, 0, 0, 0)), 16),
            ('scan per colour', _one_scan_per_colour_jpeg(*big), 16),
            ('jpeg', _upload((9000, 6000)), 52),
        ):
            with self.subTest(name=name), mock.patch.object(ImageFile.ImageFile, 'load') as load:
                with self.assertRaisesMessage(ValidationError, f'at most {limit} megapixels'):
                    compress_prescription(upload)
                load.assert_not_called()

    def test_other_jpeg_types_work_below_the_lower_limit(self):
        for name, upload in (
            ('png', _upload((4000, 4000), 'PNG')),
            ('progressive', _upload((800, 600), progressive=True)),
            ('cmyk', _upload((800, 600), mode='CMYK', color=(0, 0, 0, 0))),
            ('grey', _upload((800, 600), mode='L', color=200)),
            ('scan per colour', _one_scan_per_colour_jpeg(800, 600)),
        ):
            with self.subTest(name=name):
                data, _, _ = compress_prescription(upload)
                self.assertEqual(Image.open(io.BytesIO(data)).mode, 'RGB')

    def test_phone_jpeg_with_a_second_picture_inside(self):
        buf = io.BytesIO()
        Image.new('RGB', (800, 600)).save(
            buf, format='MPO', save_all=True, append_images=[Image.new('RGB', (80, 60))])
        self.assertEqual(Image.open(buf).format, 'MPO')
        _, width, height = compress_prescription(SimpleUploadedFile('rx.jpg', buf.getvalue()))
        self.assertEqual((width, height), (800, 600))

    def test_large_photo_is_upright_and_has_no_hidden_data(self):
        picture = Image.new('RGB', (4000, 3000), 'white')
        picture.paste('red', (0, 0, 2000, 3000))  # left half red: on top after turning
        exif = Image.Exif()
        exif[0x010F], exif[0x0112] = 'PhoneMaker', 6
        buf = io.BytesIO()
        picture.save(buf, format='JPEG', exif=exif.tobytes(), comment=b'secret comment')
        data, width, height = compress_prescription(SimpleUploadedFile('rx.jpg', buf.getvalue()))
        self.assertEqual((width, height), (1200, 1600))
        result = Image.open(io.BytesIO(data))
        self.assertEqual(dict(result.getexif()), {})
        self.assertNotIn(b'PhoneMaker', data)
        self.assertNotIn(b'secret', data)
        self.assertGreater(result.getpixel((600, 1400))[1], 240)  # bottom white
        self.assertLess(result.getpixel((600, 200))[1], 15)       # top red

    def test_transparent_png_gets_a_white_background(self):
        data, _, _ = compress_prescription(_upload((3000, 2000), 'PNG', mode='RGBA', color=(0, 0, 0, 0)))
        self.assertEqual(Image.open(io.BytesIO(data)).getpixel((50, 50)), (255, 255, 255))


class ThirtyDayRuleTests(PhotoBase):
    def setUp(self):
        super().setUp()
        cache.clear()
        self.addCleanup(cache.clear)
        self.send(_jpeg())
        self.req = AvailabilityRequest.objects.get()
        self.photo_url = reverse('prescription_image', args=[self.req.pk])

    def close(self, days_ago, status='CANCELLED'):
        AvailabilityRequest.objects.filter(pk=self.req.pk).update(
            status=status, updated_at=timezone.now() - datetime.timedelta(days=days_ago))

    def test_old_photo_is_404_at_once_for_everybody(self):
        self.close(days_ago=31)
        detail = reverse('request_detail', args=[self.req.pk])
        for user in (self.customer, self.pharmacy.owner, self.admin):
            self.client.force_login(user)
            self.assertEqual(self.client.get(self.photo_url).status_code, 404)
        self.client.logout()
        self.assertEqual(self.client.get(self.photo_url).status_code, 404)
        self.client.force_login(self.customer)
        self.assertNotContains(self.client.get(detail), 'prescriptionPhoto')  # no broken picture
        self.assertTrue(PrescriptionImage.objects.exists())  # hidden without any purge

    def test_photo_is_visible_until_day_30_and_while_the_request_is_open(self):
        self.close(days_ago=29)
        self.assertEqual(self.client.get(self.photo_url).status_code, 200)
        self.close(days_ago=60, status='PENDING')
        self.assertEqual(self.client.get(self.photo_url).status_code, 200)

    def test_home_page_and_dashboards_delete_old_photos(self):
        self.close(days_ago=31)
        photo = PrescriptionImage.objects.get()
        for name, user in (('home', None), ('customer_dashboard', self.customer),
                           ('pharmacy_dashboard', self.pharmacy.owner), ('admin_dashboard', self.admin)):
            with self.subTest(page=name):
                cache.clear()
                PrescriptionImage.objects.all().delete()
                photo.pk = None
                photo.save(force_insert=True)
                self.client.logout()
                if user:
                    self.client.force_login(user)
                self.assertEqual(self.client.get(reverse(name)).status_code, 200)
                self.assertFalse(PrescriptionImage.objects.exists())

    def test_purge_runs_at_most_once_in_6_hours(self):
        with mock.patch('requests_app.services.purge_old_prescriptions') as purge:
            self.client.get(reverse('home'))
            self.client.get(reverse('home'))
            self.client.get(reverse('customer_dashboard'))
            self.assertEqual(purge.call_count, 1)
            later = timezone.now().timestamp() + 6 * 60 * 60 + 60
            with mock.patch('django.core.cache.backends.locmem.time.time', return_value=later):
                self.client.get(reverse('home'))
            self.assertEqual(purge.call_count, 2)

    def test_pages_open_when_the_purge_fails(self):
        with mock.patch('requests_app.services.purge_old_prescriptions', side_effect=RuntimeError('database')) as purge:
            with self.assertLogs('medfind', 'ERROR'):
                self.assertEqual(self.client.get(reverse('home')).status_code, 200)
            cache.clear()
            with self.assertLogs('medfind', 'ERROR'):
                self.assertEqual(self.client.get(reverse('customer_dashboard')).status_code, 200)
            self.assertEqual(purge.call_count, 2)


class DemoShopWarningTests(PhotoBase):
    WARNING = 'Demo shop: do not send a real prescription, address or phone number'
    PRIVATE = 'Only this pharmacy and you can see it'
    PRIVATE_DETAIL = 'only the customer and this pharmacy can see it'

    def check_demo_pages(self):
        response = self.client.get(self.url)
        self.assertContains(response, self.WARNING, count=2)  # address and photo
        self.assertNotContains(response, self.PRIVATE)
        self.assertContains(response, '30 days after the request is closed, nobody can open it any more')

    def test_demo_shop(self):
        self.pharmacy.pharmacy_name = '[DEMO] Sri Sai Medicals'
        self.pharmacy.save()
        self.check_demo_pages()
        self.send(_jpeg())
        detail = self.client.get(reverse('request_detail', args=[AvailabilityRequest.objects.get().pk]))
        self.assertContains(detail, 'prescriptionPhoto')
        self.assertNotContains(detail, self.PRIVATE_DETAIL)

    def test_renamed_demo_shop_keeps_the_warning(self):
        self.pharmacy.registration_number = 'DEMO-AP-BPT-101'
        self.pharmacy.save()
        self.check_demo_pages()

    def test_demo_shop_without_delivery_warns_at_the_photo(self):
        self.pharmacy.pharmacy_name, self.pharmacy.delivers = '[DEMO] Sri Sai Medicals', False
        self.pharmacy.save()
        self.assertContains(self.client.get(self.url), self.WARNING, count=1)

    def test_real_shop_keeps_the_old_text(self):
        response = self.client.get(self.url)
        self.assertNotContains(response, 'Demo shop')
        self.assertContains(response, self.PRIVATE)
        self.send(_jpeg())
        detail = self.client.get(reverse('request_detail', args=[AvailabilityRequest.objects.get().pk]))
        self.assertContains(detail, self.PRIVATE_DETAIL)

    def test_privacy_page_mentions_demo_shops(self):
        self.assertContains(self.client.get(reverse('privacy')), 'Demo shops</strong>')
