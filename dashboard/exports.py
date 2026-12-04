"""Item 27: CSV downloads for the administrator (pharmacies, users, requests)."""
import csv
from django.contrib.auth import get_user_model
from django.http import Http404, HttpResponse
from django.utils import timezone
from django.views.decorators.http import require_GET
from accounts.decorators import admin_required
from pharmacies.models import Pharmacy
from requests_app.models import AvailabilityRequest

User = get_user_model()

# A spreadsheet runs a cell that starts with one of these as a formula ("CSV injection").
FORMULA_START = ('=', '+', '-', '@', '\t', '\r')


def safe_cell(value):
    """Item 27: turns a value into text and puts ' in front of anything that looks like a formula."""
    if value is None:
        return ''
    text = str(value)
    if text.startswith(FORMULA_START):
        return "'" + text
    return text


def csv_response(filename, header, rows):
    """Builds a CSV download. UTF-8 with BOM so Excel shows ₹ and Telugu correctly."""
    response = HttpResponse(content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    response.write('﻿')  # BOM
    writer = csv.writer(response)
    writer.writerow(header)
    for row in rows:
        writer.writerow([safe_cell(v) for v in row])
    return response


def _when(dt):
    return timezone.localtime(dt).strftime('%Y-%m-%d %H:%M') if dt else ''


def _pharmacy_rows():
    for p in Pharmacy.objects.order_by('id'):
        yield [p.id, p.pharmacy_name, p.registration_number, p.city, p.pincode,
               p.phone_number, p.get_approval_status_display(), _when(p.created_at)]


def _user_rows():
    # Never export the password hash: only the columns below are read.
    users = User.objects.order_by('id').values_list(
        'id', 'username', 'first_name', 'last_name', 'email', 'phone_number', 'role', 'date_joined'
    )
    for pk, username, first, last, email, phone, role, joined in users:
        yield [pk, username, f"{first} {last}".strip(), email, phone, role, _when(joined)]


def _request_rows():
    requests_qs = AvailabilityRequest.objects.select_related('customer', 'pharmacy', 'medicine').order_by('id')
    for r in requests_qs:
        yield [r.id, _when(r.created_at), r.customer.username, r.pharmacy.pharmacy_name,
               f"{r.medicine.medicine_name} {r.medicine.strength}", r.quantity_requested,
               r.status_label, _when(r.updated_at)]


EXPORTS = {
    'pharmacies': (
        ['ID', 'Pharmacy name', 'Licence number', 'City', 'Pincode', 'Phone', 'Status', 'Registered'],
        _pharmacy_rows,
    ),
    'users': (
        ['ID', 'Username', 'Name', 'Email', 'Phone', 'Role', 'Joined'],
        _user_rows,
    ),
    'requests': (
        ['ID', 'Created', 'Customer', 'Pharmacy', 'Medicine', 'Quantity', 'Status', 'Answered / updated'],
        _request_rows,
    ),
}


@admin_required
@require_GET
def admin_export_view(request, kind):
    """Item 27: /dashboard/admin-portal/export/<kind>.csv for kind = pharmacies, users or requests."""
    if kind not in EXPORTS:
        raise Http404("Unknown export")
    header, rows = EXPORTS[kind]
    filename = f"medifind-{kind}-{timezone.localdate():%Y-%m-%d}.csv"
    return csv_response(filename, header, rows())
