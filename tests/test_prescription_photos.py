"""Prescription photos: size limit, memory, the 30-day rule and the demo shop warning."""

from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from requests_app.models import AvailabilityRequest, PrescriptionImage
from tests.test_v3_features import V3Base, _jpeg

MB = 1024 * 1024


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
