import logging
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.core.paginator import EmptyPage, PageNotAnInteger, Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from accounts.decorators import admin_required, customer_required, pharmacy_required
from .forms import PharmacyEditForm
from .models import Pharmacy
from .services import (
    discover_nearby_pharmacies,
    get_pharmacy_detail_data,
    get_pharmacy_filter_options,
    get_pharmacy_for_user,
    is_favourite,
    paginate,
    apply_pharmacy_profile_update,
    set_closed_today,
    set_pharmacy_approval,
    toggle_favourite,
)

logger = logging.getLogger('medfind')
User = get_user_model()

# Item 26: licence checklist ticked by the admin before approving (form fields check_<name>).
APPROVAL_CHECKS = ('licence', 'address', 'phone')


def pharmacy_discovery_view(request):
    """
    Public directory and nearby discovery view for approved pharmacies.
    Supports GPS geolocation distance calculation, radius filtering, manual city/pincode search,
    and Leaflet map rendering.
    """
    search_query = request.GET.get('q', '').strip()
    city = request.GET.get('city', '').strip()
    pincode = request.GET.get('pincode', '').strip()
    compact_city = city.replace(' ', '')
    if compact_city.isdigit() and not pincode:  # digits typed in the city box are a pincode
        pincode, city = compact_city, ''
    radius = request.GET.get('radius', '').strip()
    user_lat = request.GET.get('lat', '').strip()
    user_lng = request.GET.get('lng', '').strip()
    sort_by = request.GET.get('sort', 'distance').strip()
    page = request.GET.get('page', '1').strip()
    open_now = request.GET.get('open_now') == '1'  # v3 feature 3

    page_obj, has_user_coords, map_pins, total_results, user_coords = discover_nearby_pharmacies(
        open_now=open_now,
        user_lat=user_lat,
        user_lng=user_lng,
        radius_km=radius,
        city=city,
        pincode=pincode,
        search_query=search_query,
        sort_by=sort_by,
        only_approved=True,
        page=int(page) if page.isdigit() else 1,
        per_page=9
    )

    cities, pincodes = get_pharmacy_filter_options()

    query_dict = request.GET.copy()
    query_dict.pop('page', None)
    query_string = query_dict.urlencode()

    context = {
        'page_obj': page_obj,
        'pharmacies': page_obj,
        'search_query': search_query,
        'city': city,
        'pincode': pincode,
        'radius': radius,
        'cities': cities,
        'pincodes': pincodes,
        'map_pins': map_pins,
        'total_results': total_results,
        'user_lat': user_lat,
        'user_lng': user_lng,
        'user_coords': user_coords,
        'sort_by': sort_by,
        'has_user_coords': has_user_coords,
        'query_string': query_string,
        'open_now': open_now,
    }
    return render(request, 'pharmacies/discovery.html', context)


def pharmacy_detail_view(request, pk):
    """Public detail view for approved pharmacies; unapproved pharmacies restricted to owner/admin."""
    pharmacy, inventory_items, map_pin, is_authorized = get_pharmacy_detail_data(pk, request.user)

    if not is_authorized:
        messages.warning(request, "This pharmacy is pending administrative verification.")
        return redirect('search_medicines')

    # Item 30: the licence number is shown to everyone on this page (still hidden in search
    # and discovery). can_see_licence now only controls the approval history.
    can_see_licence = request.user.is_authenticated and (
        request.user == pharmacy.owner or request.user.is_admin_user
    )
    # Review N39: paginate the stock list (database-side).
    inventory_page = paginate(inventory_items, request.GET.get('page', 1), 20)
    # F5: approval history for the owner and admins only (same rule as the licence number).
    approval_history = pharmacy.approval_logs.select_related('changed_by')[:20] if can_see_licence else None
    return render(request, 'pharmacies/detail.html', {
        'pharmacy': pharmacy,
        'inventory_items': inventory_page,
        'map_pin': map_pin,
        'can_see_licence': can_see_licence,
        'approval_history': approval_history,
        'is_favourite': is_favourite(request.user, pharmacy),  # v3 feature 8
        'share_url': request.build_absolute_uri(request.path),  # v3 feature 9
    })


@customer_required
@require_POST
def toggle_favourite_view(request, pk):
    """v3 feature 8: save or remove a shop (customers only)."""
    pharmacy = get_object_or_404(Pharmacy, pk=pk, is_approved=True)
    if not request.user.is_customer:
        messages.error(request, "Only customer accounts can save favourite shops.")
    elif toggle_favourite(request.user, pharmacy):
        messages.success(request, f"{pharmacy.pharmacy_name} was added to your favourite shops.")
    else:
        messages.info(request, f"{pharmacy.pharmacy_name} was removed from your favourite shops.")
    return redirect('pharmacy_detail', pk=pharmacy.pk)


@pharmacy_required
@require_POST
def toggle_closed_today_view(request):
    """v3 feature 4: the owner's "Closed today" switch (overrides opening hours for today)."""
    pharmacy = get_pharmacy_for_user(request.user)
    if not pharmacy:
        messages.error(request, "No pharmacy profile found linked to your account.")
        return redirect('dashboard')
    closed = request.POST.get('closed') == '1'
    set_closed_today(pharmacy, closed)
    if closed:
        messages.success(request, "Your shop shows as closed for the rest of today. It opens normally tomorrow.")
    else:
        messages.success(request, "Your shop follows its normal opening hours again.")
    return redirect('pharmacy_dashboard')


@pharmacy_required
def edit_pharmacy_profile_view(request):
    """Allows pharmacy owners to update their facility details and coordinates."""
    pharmacy = get_pharmacy_for_user(request.user)
    if not pharmacy:
        messages.error(request, "No pharmacy profile found linked to your account.")
        return redirect('dashboard')

    if request.method == 'POST':
        form = PharmacyEditForm(request.POST, instance=pharmacy)
        if form.is_valid():
            pharmacy, needs_reapproval = apply_pharmacy_profile_update(form, request.user)
            logger.info("Pharmacy profile updated: '%s' by owner: %s", pharmacy.pharmacy_name, request.user.username)
            if needs_reapproval:
                messages.warning(
                    request,
                    "Pharmacy profile updated. Because you changed the name, address or location, "
                    "your pharmacy is hidden from search until an administrator approves it again."
                )
            else:
                messages.success(request, "Pharmacy profile updated successfully.")
            return redirect('pharmacy_dashboard')
    else:
        form = PharmacyEditForm(instance=pharmacy)

    return render(request, 'pharmacies/edit_profile.html', {
        'form': form,
        'pharmacy': pharmacy,
    })


@admin_required
def admin_pharmacy_list_view(request):
    """Admin-only pharmacy directory with approval filtering, search, and pagination."""
    status_filter = request.GET.get('status', 'all').strip().lower()
    search_q = request.GET.get('q', '').strip()

    pharmacies = Pharmacy.objects.select_related('owner').order_by('-created_at')

    if status_filter == 'pending':
        pharmacies = pharmacies.filter(approval_status=Pharmacy.STATUS_PENDING)
    elif status_filter == 'approved':
        pharmacies = pharmacies.filter(approval_status=Pharmacy.STATUS_APPROVED)
    elif status_filter == 'revoked':
        pharmacies = pharmacies.filter(approval_status=Pharmacy.STATUS_REVOKED)

    if search_q:
        pharmacies = pharmacies.filter(
            Q(pharmacy_name__icontains=search_q) |
            Q(registration_number__icontains=search_q) |
            Q(city__icontains=search_q) |
            Q(owner__username__icontains=search_q) |
            Q(owner__email__icontains=search_q)
        )

    paginator = Paginator(pharmacies, 15)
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

    return render(request, 'pharmacies/admin_list.html', {
        'pharmacies': page_obj,
        'page_obj': page_obj,
        'status_filter': status_filter,
        'search_q': search_q,
        'query_string': query_string,
        'total_count': paginator.count,
        # Manual testing M5: the "All (N)" button shows every pharmacy, not the filtered count.
        'all_count': Pharmacy.objects.count(),
    })


@admin_required
@require_POST
def toggle_pharmacy_approval_view(request, pk):
    """
    Sets pharmacy approval via POST (review N5). The form must send
    action=approve or action=revoke; the URL name is kept for compatibility
    but it no longer toggles.
    """
    action = request.POST.get('action', '').strip().lower()
    if action not in ('approve', 'revoke'):
        messages.error(request, "Invalid approval action.")
        return redirect('admin_pharmacy_list')
    reason = request.POST.get('reason', '').strip()
    if action == 'approve':
        # Item 26: the admin must tick the licence checklist before approving.
        missing = [name for name in APPROVAL_CHECKS if not request.POST.get(f'check_{name}')]
        if missing:
            messages.error(request, "Tick all checks before approving.")
            return redirect('admin_pharmacy_list')
        checks = "Checks: " + ', '.join(APPROVAL_CHECKS)
        reason = f"{checks}. {reason}" if reason else checks
    pharmacy, changed, msg = set_pharmacy_approval(pk, action == 'approve', request.user, reason=reason)
    if changed:
        messages.success(request, msg)
    else:
        messages.info(request, msg)
    next_url = request.POST.get('next', '')
    if next_url == 'admin_dashboard':
        return redirect('admin_dashboard')
    return redirect('admin_pharmacy_list')


@admin_required
def admin_user_list_view(request):
    """Admin-only view listing all users (customers and pharmacy owners) with search and pagination."""
    from django.db.models import Q
    role_filter = request.GET.get('role', 'all').strip().lower()
    search_q = request.GET.get('q', '').strip()

    users = User.objects.exclude(role='ADMIN').order_by('-date_joined')

    if role_filter == 'customer':
        users = users.filter(role='CUSTOMER')
    elif role_filter == 'pharmacy':
        users = users.filter(role='PHARMACY')

    if search_q:
        users = users.filter(
            Q(username__icontains=search_q) |
            Q(email__icontains=search_q) |
            Q(first_name__icontains=search_q) |
            Q(last_name__icontains=search_q) |
            Q(phone_number__icontains=search_q)
        )

    paginator = Paginator(users, 20)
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

    return render(request, 'pharmacies/admin_user_list.html', {
        'users': page_obj,
        'page_obj': page_obj,
        'role_filter': role_filter,
        'search_q': search_q,
        'query_string': query_string,
        'total_count': paginator.count,
        'all_count': User.objects.exclude(role='ADMIN').count(),  # manual testing M5
    })


@admin_required
def admin_request_monitor_view(request):
    """Admin-only view for monitoring all platform availability requests with status filter and pagination."""
    from requests_app.models import AvailabilityRequest
    from django.db.models import Q

    status_filter = request.GET.get('status', 'all').strip().upper()
    search_q = request.GET.get('q', '').strip()

    requests_qs = AvailabilityRequest.objects.select_related(
        'customer', 'pharmacy', 'medicine'
    ).order_by('-created_at')

    if status_filter and status_filter != 'ALL':
        requests_qs = requests_qs.filter(status=status_filter)

    if search_q:
        requests_qs = requests_qs.filter(
            Q(customer__username__icontains=search_q) |
            Q(pharmacy__pharmacy_name__icontains=search_q) |
            Q(medicine__medicine_name__icontains=search_q)
        )

    paginator = Paginator(requests_qs, 15)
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

    return render(request, 'pharmacies/admin_request_monitor.html', {
        'requests': page_obj,
        'page_obj': page_obj,
        'status_filter': status_filter if status_filter != 'ALL' else 'all',
        'search_q': search_q,
        'query_string': query_string,
        'total_count': paginator.count,
        'all_count': AvailabilityRequest.objects.count(),  # manual testing M5
    })
