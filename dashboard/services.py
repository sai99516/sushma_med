import datetime
import logging
from typing import Any, Dict, List
from django.contrib.auth import get_user_model
from django.db.models import Count, Q
from django.db.models.functions import Lower
from django.utils import timezone
from inventory.models import Inventory, StockReport
from inventory.services import get_inventory_counts, get_stock_alerts
from medicines.models import Medicine, SearchLog
from pharmacies.models import Pharmacy
from pharmacies.services import get_favourite_pharmacies
from requests_app.models import AvailabilityRequest, Notification

logger = logging.getLogger('medfind')
User = get_user_model()


def get_home_page_metrics() -> Dict[str, Any]:
    """
    Computes public landing page metrics.
    """
    total_approved_pharmacies = Pharmacy.objects.filter(is_approved=True).count()
    total_medicines = Medicine.objects.filter(is_active=True).count()
    total_in_stock_listings = Inventory.objects.not_expired().filter(  # v3 feature 7
        pharmacy__is_approved=True,
        medicine__is_active=True,
        availability_status='IN_STOCK'
    ).count()

    categories = Medicine.CATEGORY_CHOICES[:6]
    featured_pharmacies = Pharmacy.objects.filter(is_approved=True).order_by('-created_at')[:3]

    return {
        'total_pharmacies': total_approved_pharmacies,
        'total_medicines': total_medicines,
        'total_in_stock': total_in_stock_listings,
        'categories': categories,
        'featured_pharmacies': featured_pharmacies,
    }


def get_customer_dashboard_metrics(user, unread_count=None) -> Dict[str, Any]:
    """
    Computes customer dashboard metrics using a single consolidated aggregate query.
    Eliminates redundant round-trips and includes cancelled counts and unread notifications.
    """
    import datetime
    from django.utils import timezone

    req_counts = AvailabilityRequest.objects.filter(customer=user).aggregate(
        total=Count('id'),
        pending=Count('id', filter=Q(status='PENDING')),
        confirmed=Count('id', filter=Q(status='CONFIRMED')),
        partial=Count('id', filter=Q(status='PARTIAL')),
        unavailable=Count('id', filter=Q(status='UNAVAILABLE')),
        cancelled=Count('id', filter=Q(status='CANCELLED')),
        out_for_delivery=Count('id', filter=Q(status='OUT_FOR_DELIVERY')),
        delivered=Count('id', filter=Q(status='DELIVERED')),
    )

    recent_requests = AvailabilityRequest.objects.filter(
        customer=user
    ).select_related('pharmacy', 'medicine').order_by('-created_at')[:6]

    recent_notifications = Notification.objects.filter(user=user).order_by('-created_at')[:5]
    # Review N39: the view passes the count already computed for the navbar.
    if unread_count is None:
        unread_count = Notification.objects.filter(user=user, is_read=False).count()
    unread_notifications_count = unread_count

    # Time-based personalized greeting
    now = timezone.localtime(timezone.now()) if timezone.is_aware(timezone.now()) else datetime.datetime.now()
    current_hour = now.hour
    if current_hour < 12:
        greeting = "Good morning"
    elif current_hour < 17:
        greeting = "Good afternoon"
    else:
        greeting = "Good evening"

    customer_display_name = (
        user.get_full_name() if user.get_full_name() else (user.first_name or user.username)
    )

    return {
        'greeting': greeting,
        'customer_display_name': customer_display_name,
        'total_requests': req_counts['total'] or 0,
        'pending_requests': req_counts['pending'] or 0,
        'confirmed_requests': req_counts['confirmed'] or 0,
        'partial_requests': req_counts['partial'] or 0,
        'unavailable_requests': req_counts['unavailable'] or 0,
        'cancelled_requests': req_counts['cancelled'] or 0,
        'out_for_delivery_requests': req_counts['out_for_delivery'] or 0,
        'delivered_requests': req_counts['delivered'] or 0,
        'favourite_pharmacies': list(get_favourite_pharmacies(user)[:6]),  # v3 feature 8
        'unread_notifications_count': unread_notifications_count,
        'recent_requests': recent_requests,
        'recent_notifications': recent_notifications,
    }


def get_not_found_searches(pharmacy: Pharmacy, days: int = 30, limit: int = 10) -> List[Dict[str, Any]]:
    """
    Item 21: what people searched for near this pharmacy but did not find in stock.
    SearchLog rows with 0 in-stock results in the last 30 days, in the pharmacy's town
    (or with no town given), grouped by query, top 10 by count. Searches are anonymous.
    """
    since = timezone.now() - datetime.timedelta(days=days)
    return list(
        SearchLog.objects.filter(in_stock_results=0, created_at__gte=since)
        .filter(Q(city='') | Q(city__iexact=pharmacy.city))
        .annotate(search=Lower('query'))  # "Dolo" and "dolo" count as one search
        .values('search')
        .annotate(count=Count('id'))
        .order_by('-count', 'search')[:limit]
    )


def get_pharmacy_dashboard_metrics(pharmacy: Pharmacy) -> Dict[str, Any]:
    """
    Computes pharmacy dashboard analytics, stock distributions, low-stock monitoring alerts,
    and recent operational activity.
    """
    inv_counts = get_inventory_counts(pharmacy)
    total_catalog_medicines = Medicine.objects.filter(is_active=True).count()  # review P8: archived excluded

    req_counts = AvailabilityRequest.objects.filter(pharmacy=pharmacy).aggregate(
        total=Count('id'),
        pending=Count('id', filter=Q(status='PENDING')),
        confirmed=Count('id', filter=Q(status='CONFIRMED')),
        unavailable=Count('id', filter=Q(status='UNAVAILABLE')),
    )

    recent_requests = AvailabilityRequest.objects.filter(
        pharmacy=pharmacy
    ).select_related('customer', 'medicine').order_by('-created_at')[:6]

    recent_inventory = Inventory.objects.filter(
        pharmacy=pharmacy
    ).select_related('medicine').order_by('-updated_at')[:6]

    # Dedicated Low Stock & Out of Stock Monitoring List
    low_stock_alerts = Inventory.objects.filter(
        pharmacy=pharmacy,
        availability_status__in=['LOW_STOCK', 'OUT_OF_STOCK']
    ).select_related('medicine').order_by('quantity', '-updated_at')[:6]

    return {
        'pharmacy': pharmacy,
        'total_items': inv_counts['total_count'],
        'in_stock_count': inv_counts['in_stock_count'],
        'low_stock_count': inv_counts['low_stock_count'],
        'out_stock_count': inv_counts['out_stock_count'],
        'total_catalog_medicines': total_catalog_medicines,
        'pending_requests_count': req_counts['pending'] or 0,
        'total_requests_count': req_counts['total'] or 0,
        'recent_requests': recent_requests,
        'recent_inventory': recent_inventory,
        'low_stock_alerts': low_stock_alerts,
        'not_found_searches': get_not_found_searches(pharmacy),  # Item 21
        'stock_alerts': get_stock_alerts(pharmacy),  # v3 features 6 and 7
        'chart_labels': ['In Stock (>10)', 'Low Stock (1–10 units)', 'Out of Stock (0)'],
        'chart_data': [
            inv_counts['in_stock_count'],
            inv_counts['low_stock_count'],
            inv_counts['out_stock_count']
        ],
    }


def get_admin_statistics(days: int = 30) -> Dict[str, Any]:
    """
    Item 25: three small statistics for the admin dashboard (all aggregated in the database).
    - top searched medicines (last 30 days) with how many of those searches found nothing in stock
    - unanswered requests: PENDING for more than 24 hours (count + the 10 oldest)
    - busy towns: requests in the last 30 days per pharmacy town (top 5)
    """
    now = timezone.now()
    since = now - datetime.timedelta(days=days)

    top_searches = list(
        SearchLog.objects.filter(created_at__gte=since)
        .annotate(search=Lower('query'))
        .values('search')
        .annotate(count=Count('id'), not_found=Count('id', filter=Q(in_stock_results=0)))
        .order_by('-count', 'search')[:10]
    )

    old_pending = AvailabilityRequest.objects.filter(
        status='PENDING', created_at__lt=now - datetime.timedelta(hours=24)
    )
    unanswered_count = old_pending.count()
    oldest_unanswered = list(
        old_pending.select_related('pharmacy', 'medicine').order_by('created_at')[:10]
    )

    busy_towns = list(
        AvailabilityRequest.objects.filter(created_at__gte=since)
        .values('pharmacy__city')
        .annotate(count=Count('id'))
        .order_by('-count', 'pharmacy__city')[:5]
    )

    return {
        'top_searches': top_searches,
        'unanswered_count': unanswered_count,
        'oldest_unanswered': oldest_unanswered,
        'busy_towns': busy_towns,
    }


def get_admin_dashboard_metrics() -> Dict[str, Any]:
    """
    Computes system-wide operational metrics using grouped aggregations.
    Consolidates user counts, pharmacy verification counts, and request status breakdowns.
    """
    # 1. Grouped User counts (1 query)
    user_counts = User.objects.aggregate(
        customers=Count('id', filter=Q(role='CUSTOMER')),
        pharmacy_owners=Count('id', filter=Q(role='PHARMACY')),
    )

    # 2. Grouped Pharmacy verification counts (1 query)
    pharmacy_counts = Pharmacy.objects.aggregate(
        total=Count('id'),
        pending=Count('id', filter=Q(approval_status=Pharmacy.STATUS_PENDING)),
        approved=Count('id', filter=Q(approval_status=Pharmacy.STATUS_APPROVED)),
        revoked=Count('id', filter=Q(approval_status=Pharmacy.STATUS_REVOKED)),
    )

    # 3. Grouped request status counts (1 query)
    request_counts = AvailabilityRequest.objects.aggregate(
        total=Count('id'),
        active=Count('id', filter=Q(status='PENDING')),
        # Completed = the pharmacy answered, including home deliveries on the way or done.
        completed=Count('id', filter=Q(status__in=(
            'CONFIRMED', 'PARTIAL', 'UNAVAILABLE', 'OUT_FOR_DELIVERY', 'DELIVERED'))),
        cancelled=Count('id', filter=Q(status='CANCELLED')),
    )

    total_medicines = Medicine.objects.count()
    total_inventory = Inventory.objects.count()

    pending_pharmacies_list = Pharmacy.objects.filter(
        approval_status=Pharmacy.STATUS_PENDING
    ).select_related('owner').order_by('-created_at')[:5]

    recent_requests = AvailabilityRequest.objects.select_related(
        'customer', 'pharmacy', 'medicine'
    ).order_by('-created_at')[:6]

    # Category breakdown for Chart.js
    category_counts = Medicine.objects.values('category').annotate(
        count=Count('id')
    ).order_by('-count')[:6]

    cat_labels = [c['category'] for c in category_counts]
    cat_data = [c['count'] for c in category_counts]

    return {
        'total_customers': user_counts['customers'] or 0,
        'total_pharmacy_owners': user_counts['pharmacy_owners'] or 0,
        'total_pharmacies': pharmacy_counts['total'] or 0,
        'pending_approvals': pharmacy_counts['pending'] or 0,
        'approved_pharmacies': pharmacy_counts['approved'] or 0,
        'revoked_pharmacies': pharmacy_counts['revoked'] or 0,
        'total_medicines': total_medicines,
        'total_inventory': total_inventory,
        'total_requests': request_counts['total'] or 0,
        'active_requests': request_counts['active'] or 0,
        'completed_requests': request_counts['completed'] or 0,
        'cancelled_requests': request_counts['cancelled'] or 0,
        'pending_pharmacies_list': pending_pharmacies_list,
        'recent_requests': recent_requests,
        'cat_labels': cat_labels,
        'cat_data': cat_data,
        'open_stock_reports': StockReport.objects.filter(is_resolved=False).count(),  # v3 feature 5
        **get_admin_statistics(),  # Item 25
    }
