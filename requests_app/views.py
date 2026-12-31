import logging
from django.contrib import messages
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import ValidationError
from django.core.paginator import EmptyPage, PageNotAnInteger, Paginator
from django.db.models import Count, Exists, OuterRef, Q
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from accounts.decorators import customer_required, pharmacy_required
from medicines.models import Medicine
from pharmacies.models import Pharmacy
from pharmacies.services import get_pharmacy_for_user
from .forms import AvailabilityRequestCreateForm, DeliveryRequestForm, PharmacyResponseForm
from .images import compress_prescription
from .models import AvailabilityRequest, PrescriptionImage
from .services import (
    add_stock_alert,
    cancel_availability_inquiry,
    create_availability_inquiry,
    get_pharmacy_inbox_counts,
    mark_request_notifications_read,
    can_view_prescription,
    remove_stock_alert,
    respond_to_availability_inquiry,
    update_delivery_status,
    visible_prescriptions,
)

logger = logging.getLogger('medfind')


@customer_required
def create_request_view(request, pharmacy_id, medicine_id):
    """Submits a customer availability inquiry to an approved pharmacy."""
    # F7: admins may view customer pages, but only customers send requests.
    if not request.user.is_customer:
        messages.error(request, "Only customer accounts can send availability requests.")
        return redirect('dashboard')
    pharmacy = get_object_or_404(Pharmacy.objects.select_related('owner'), pk=pharmacy_id, is_approved=True)
    # Item 29: Schedule X medicines are never requestable.
    medicine = get_object_or_404(Medicine.objects.exclude(schedule=Medicine.SCHEDULE_X), pk=medicine_id, is_active=True)

    # Pharmacy owners cannot send requests to their own pharmacy
    if request.user == pharmacy.owner:
        messages.warning(request, "You cannot send an availability request to your own pharmacy.")
        return redirect('search_medicines')

    if request.method == 'POST':
        form = AvailabilityRequestCreateForm(request.POST)
        extra_form = DeliveryRequestForm(request.POST, request.FILES)  # v3 features 2 and 10
        if form.is_valid() and extra_form.is_valid():
            try:
                prescription = None
                upload = extra_form.cleaned_data.get('prescription')
                if upload:
                    prescription = compress_prescription(upload)
                create_availability_inquiry(
                    customer=request.user,
                    pharmacy=pharmacy,
                    medicine=medicine,
                    quantity_requested=form.cleaned_data['quantity_requested'],
                    request_message=form.cleaned_data.get('request_message', ''),
                    delivery=extra_form.delivery_data(),
                    prescription=prescription,
                )
            except ValidationError as e:
                messages.error(request, " ".join(e.messages))
            else:
                messages.success(
                    request,
                    f"Your request for '{medicine.medicine_name}' has been sent to {pharmacy.pharmacy_name}. You can track responses in your dashboard."
                )
                return redirect('customer_requests')
    else:
        form = AvailabilityRequestCreateForm()
        extra_form = DeliveryRequestForm(initial={'delivery_phone': request.user.phone_number})

    return render(request, 'requests/create.html', {
        'form': form,
        'extra_form': extra_form,
        'pharmacy': pharmacy,
        'medicine': medicine,
    })


@customer_required
def customer_requests_list_view(request):
    """Displays the customer's request history with status filters, counts, and pagination."""
    requests_qs = AvailabilityRequest.objects.filter(
        customer=request.user
    ).select_related('pharmacy', 'medicine').order_by('-created_at')

    status_filter = request.GET.get('status', '').strip().upper()
    if status_filter in AvailabilityRequest.ALL_STATUSES:
        requests_qs = requests_qs.filter(status=status_filter)
    else:
        status_filter = ''

    # Compute status breakdown counts for customer tabs in a single query
    counts = AvailabilityRequest.objects.filter(customer=request.user).aggregate(
        total=Count('id'),
        pending=Count('id', filter=Q(status='PENDING')),
        confirmed=Count('id', filter=Q(status='CONFIRMED')),
        partial=Count('id', filter=Q(status='PARTIAL')),
        unavailable=Count('id', filter=Q(status='UNAVAILABLE')),
        cancelled=Count('id', filter=Q(status='CANCELLED')),
        out_for_delivery=Count('id', filter=Q(status='OUT_FOR_DELIVERY')),
        delivered=Count('id', filter=Q(status='DELIVERED')),
    )

    # Paginate requests: 10 per page
    paginator = Paginator(requests_qs, 10)
    page_num = request.GET.get('page', 1)
    try:
        page_obj = paginator.page(page_num)
    except PageNotAnInteger:
        page_obj = paginator.page(1)
    except EmptyPage:
        page_obj = paginator.page(paginator.num_pages if paginator.num_pages > 0 else 1)

    # Preserve status parameter in pagination URLs
    query_dict = request.GET.copy()
    query_dict.pop('page', None)
    query_string = query_dict.urlencode()

    return render(request, 'requests/customer_list.html', {
        'requests': page_obj,
        'page_obj': page_obj,
        'status_filter': status_filter,
        'counts': counts,
        'query_string': query_string,
        'total_count': counts['total'] or 0,
    })


@pharmacy_required
def pharmacy_inbox_view(request):
    """Displays incoming requests for the authenticated pharmacy with status badges and pagination."""
    pharmacy = get_pharmacy_for_user(request.user)
    if not pharmacy:
        messages.error(request, "No pharmacy record found for your account.")
        return redirect('dashboard')

    inbox_qs = AvailabilityRequest.objects.filter(
        pharmacy=pharmacy
    ).select_related('customer', 'medicine').order_by('-created_at')

    status_filter = request.GET.get('status', 'PENDING').strip().upper()
    if status_filter not in ('ALL', ''):
        inbox_qs = inbox_qs.filter(status=status_filter)
    else:
        status_filter = 'ALL'

    # Consolidated single aggregate query for inbox status counts
    counts = get_pharmacy_inbox_counts(pharmacy)

    paginator = Paginator(inbox_qs, 10)
    page_num = request.GET.get('page', 1)
    try:
        page_obj = paginator.page(page_num)
    except PageNotAnInteger:
        page_obj = paginator.page(1)
    except EmptyPage:
        page_obj = paginator.page(paginator.num_pages if paginator.num_pages > 0 else 1)

    query_dict = request.GET.copy()
    query_dict.pop('page', None)
    query_string = query_dict.urlencode()

    return render(request, 'requests/pharmacy_inbox.html', {
        'requests': page_obj,
        'page_obj': page_obj,
        'pharmacy': pharmacy,
        'status_filter': status_filter,
        'query_string': query_string,
        'total_count': counts['total_count'],
        'pending_count': counts['pending_count'],
        'confirmed_count': counts['confirmed_count'],
        'partial_count': counts['partial_count'],
        'unavailable_count': counts['unavailable_count'],
        'cancelled_count': counts['cancelled_count'],
        'out_for_delivery_count': counts['out_for_delivery_count'],
        'delivered_count': counts['delivered_count'],
    })


@pharmacy_required
def respond_request_view(request, pk):
    """Allows pharmacy owners to confirm, decline, or provide notes on requests."""
    pharmacy = get_pharmacy_for_user(request.user)
    req_obj = get_object_or_404(
        AvailabilityRequest.objects.select_related('customer', 'medicine')
        .annotate(has_photo=Exists(PrescriptionImage.objects.filter(request=OuterRef('pk')))),
        pk=pk,
        pharmacy=pharmacy
    )

    # Manual testing M6: opening the request marks its "new request" notification read.
    mark_request_notifications_read(req_obj, request.user)

    if pharmacy.approval_status == Pharmacy.STATUS_REVOKED:
        messages.error(request, "Your pharmacy's approval has been revoked, so it cannot answer requests.")
        return redirect('pharmacy_inbox')

    if req_obj.status == 'CANCELLED':
        if req_obj.cancel_reason in ('', AvailabilityRequest.CANCEL_CUSTOMER):
            messages.warning(request, f"Request #{req_obj.id} was cancelled by the customer and cannot be modified.")
        else:
            messages.warning(request, f"Request #{req_obj.id} cannot be modified ({req_obj.status_label}).")
        return redirect('pharmacy_inbox')

    # Review N3: a request can be answered only once.
    if req_obj.status != 'PENDING':
        messages.info(request, f"Request #{req_obj.id} has already been answered ({req_obj.status_label}).")
        return redirect('pharmacy_inbox')

    if request.method == 'POST':
        form = PharmacyResponseForm(request.POST, instance=req_obj)
        if form.is_valid():
            try:
                respond_to_availability_inquiry(
                    request_id=pk,
                    pharmacy=pharmacy,
                    status=form.cleaned_data['status'],
                    pharmacy_response=form.cleaned_data.get('pharmacy_response', ''),
                    available_quantity=form.cleaned_data.get('available_quantity'),
                )
                messages.success(request, f"Response recorded for Request #{req_obj.id}.")
                return redirect('pharmacy_inbox')
            except ValidationError as e:
                # Known business-rule message written by us (e.g. already answered).
                messages.error(request, " ".join(e.messages))
            except Exception:
                logger.exception("Unexpected error while responding to request #%s", pk)
                messages.error(request, "Could not record your response due to a system error. Please try again.")
    else:
        form = PharmacyResponseForm(instance=req_obj)

    return render(request, 'requests/respond.html', {
        'form': form,
        'req_obj': req_obj,
        'pharmacy': pharmacy,
    })


@customer_required
@require_POST
def cancel_request_view(request, pk):
    """Allows customers to cancel pending requests via POST."""
    success, msg = cancel_availability_inquiry(pk, request.user)
    if success:
        messages.success(request, msg)
    else:
        messages.error(request, msg)
    return redirect('customer_requests')


def _alert_medicine_or_redirect(request, medicine_id):
    """Item 16: shared checks for the alert views. Returns (medicine, redirect_response)."""
    medicine = get_object_or_404(
        Medicine.objects.exclude(schedule=Medicine.SCHEDULE_X), pk=medicine_id, is_active=True
    )
    if not request.user.is_customer:  # admins pass customer_required but do not get alerts
        messages.error(request, "Only customer accounts can set stock alerts.")
        return medicine, redirect('medicine_detail', pk=medicine.pk)
    return medicine, None


@customer_required
@require_POST
def stock_alert_add_view(request, medicine_id):
    """Item 16: 'Notify me when back in stock'."""
    medicine, blocked = _alert_medicine_or_redirect(request, medicine_id)
    if blocked:
        return blocked
    add_stock_alert(request.user, medicine)
    messages.success(request, f"Alert is on: we will notify you when {medicine.medicine_name} is back in stock.")
    return redirect('medicine_detail', pk=medicine.pk)


@customer_required
@require_POST
def stock_alert_remove_view(request, medicine_id):
    """Item 16: cancel the back-in-stock alert."""
    medicine, blocked = _alert_medicine_or_redirect(request, medicine_id)
    if blocked:
        return blocked
    remove_stock_alert(request.user, medicine)
    messages.success(request, f"Alert for {medicine.medicine_name} cancelled.")
    return redirect('medicine_detail', pk=medicine.pk)


# ---------------------------------------------------------------------------
# v3 features 2 and 10: request details, delivery steps, prescription photo
# ---------------------------------------------------------------------------

def _request_for_participant(request, pk):
    """The request if the user is its customer or the owner of its pharmacy, else 404."""
    if not request.user.is_authenticated:
        raise Http404
    req_obj = get_object_or_404(
        AvailabilityRequest.objects.select_related('customer', 'medicine', 'pharmacy')
        .annotate(has_photo=Exists(visible_prescriptions().filter(request=OuterRef('pk')))),
        pk=pk,
    )
    if not can_view_prescription(request.user, req_obj):
        raise Http404
    return req_obj


def request_detail_view(request, pk):
    """One request with its delivery details and prescription photo (customer and shop owner only)."""
    if not request.user.is_authenticated:
        return redirect_to_login(request.get_full_path())
    req_obj = _request_for_participant(request, pk)
    is_owner = request.user.pk == req_obj.pharmacy.owner_id
    if is_owner:
        mark_request_notifications_read(req_obj, request.user)
    return render(request, 'requests/detail.html', {
        'req_obj': req_obj,
        'is_owner': is_owner,
        'pharmacy': req_obj.pharmacy,
    })


@pharmacy_required
@require_POST
def delivery_step_view(request, pk):
    """v3 feature 2: the owner marks a delivery request Out for Delivery or Delivered."""
    pharmacy = get_pharmacy_for_user(request.user)
    if not pharmacy:
        raise Http404
    try:
        req_obj = update_delivery_status(pk, pharmacy, request.POST.get('status', ''))
    except ValidationError as e:
        messages.error(request, " ".join(e.messages))
    else:
        messages.success(request, f"Request #{req_obj.pk}: {req_obj.get_status_display()}.")
    return redirect('request_detail', pk=pk)


def prescription_image_view(request, pk):
    """
    v3 feature 10: the photo itself. Only the customer and the pharmacy owner of this request;
    everyone else (admins too) gets 404, and so does everybody 30 days after the request is closed. Never cached by the browser or the service worker.
    """
    req_obj = _request_for_participant(request, pk)
    photo = visible_prescriptions().filter(request=req_obj).first()
    if photo is None:
        raise Http404
    response = HttpResponse(bytes(photo.image), content_type=photo.content_type)
    response['Cache-Control'] = 'private, no-store'
    response['Content-Disposition'] = f'inline; filename="prescription-{req_obj.pk}.jpg"'
    response['X-Content-Type-Options'] = 'nosniff'
    return response
