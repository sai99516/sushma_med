import logging
from django.contrib import messages
from django.core.paginator import EmptyPage, PageNotAnInteger, Paginator
from django.db import IntegrityError, transaction
from django.http import QueryDict
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST
from django.core.exceptions import ValidationError
from accounts.decorators import admin_required, customer_required, pharmacy_required
from dashboard.exports import csv_response
from pharmacies.services import get_pharmacy_for_user
from requests_app.services import cancel_pending_requests_for_medicine
from .forms import InventoryAddForm, InventoryEditForm, StockReportForm, StockUploadForm
from .models import Inventory, StockReport
from .services import (
    CSV_COLUMNS,
    QUICK_ACTIONS,
    add_or_update_inventory,
    delete_inventory_item,
    get_filtered_inventory,
    get_inventory_counts,
    import_stock_csv,
    quick_update_stock,
    report_wrong_stock,
    resolve_stock_report,
    sample_csv_rows,
)

logger = logging.getLogger('medfind')


def _revoked_redirect(request, pharmacy):
    """Review N19: a revoked pharmacy cannot change its stock."""
    if pharmacy is not None and pharmacy.is_revoked:
        messages.error(request, "Your pharmacy's approval has been revoked, so stock cannot be changed.")
        return redirect('inventory_list')
    return None


@pharmacy_required
def inventory_list_view(request):
    """Displays pharmacy inventory with search, status filtering, sorting, pagination, and stock counts."""
    pharmacy = get_pharmacy_for_user(request.user)
    if not pharmacy:
        messages.error(request, "No pharmacy record found for your user account.")
        return redirect('dashboard')

    query = request.GET.get('q', '').strip()
    status_filter = request.GET.get('status', '').strip()
    sort_by = request.GET.get('sort', 'updated').strip()

    items = get_filtered_inventory(pharmacy, query=query, status_filter=status_filter, sort_by=sort_by)
    counts = get_inventory_counts(pharmacy)

    paginator = Paginator(items, 10)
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

    context = {
        'pharmacy': pharmacy,
        'items': page_obj,
        'page_obj': page_obj,
        'query': query,
        'status_filter': status_filter,
        'sort_by': sort_by,
        'query_string': query_string,
        'total_count': counts['total_count'],
        'in_stock_count': counts['in_stock_count'],
        'low_stock_count': counts['low_stock_count'],
        'out_stock_count': counts['out_stock_count'],
    }
    return render(request, 'inventory/list.html', context)


@pharmacy_required
def inventory_add_view(request):
    """Allows pharmacy owners to stock medicines from the global catalog."""
    pharmacy = get_pharmacy_for_user(request.user)
    if not pharmacy:
        messages.error(request, "You must have a registered pharmacy to manage inventory.")
        return redirect('dashboard')
    blocked = _revoked_redirect(request, pharmacy)
    if blocked:
        return blocked

    if request.method == 'POST':
        form = InventoryAddForm(request.POST)
        if form.is_valid():
            medicine = form.cleaned_data['medicine']
            quantity = form.cleaned_data['quantity']
            price = form.cleaned_data.get('price')  # Item 5

            try:
                item, created = add_or_update_inventory(pharmacy, medicine, quantity, price, extra={
                    'min_quantity': form.cleaned_data.get('min_quantity'),
                    'expiry_date': form.cleaned_data.get('expiry_date'),
                })
                if not created:
                    messages.info(
                        request,
                        f"'{medicine.medicine_name}' was already in your inventory. Stock quantity was updated to {quantity} units."
                    )
                else:
                    messages.success(
                        request,
                        f"Added {medicine.medicine_name} ({quantity} units) to inventory."
                    )
                return redirect('inventory_list')
            except IntegrityError:
                logger.warning("Integrity error caught while adding inventory item for pharmacy %s", pharmacy.pharmacy_name)
                messages.error(request, "An inventory record for this medicine already exists.")
    else:
        form = InventoryAddForm()

    return render(request, 'inventory/add.html', {'form': form, 'pharmacy': pharmacy})


@pharmacy_required
def inventory_edit_view(request, pk):
    """Allows pharmacy owners to modify stock quantities for owned items."""
    pharmacy = get_pharmacy_for_user(request.user)
    blocked = _revoked_redirect(request, pharmacy)
    if blocked:
        return blocked
    # Enforce multi-tenant isolation: cannot edit inventory of other pharmacies!
    inventory_item = get_object_or_404(
        Inventory.objects.select_related('medicine'),
        pk=pk,
        pharmacy=pharmacy
    )

    if request.method == 'POST':
        form = InventoryEditForm(request.POST, instance=inventory_item)
        if form.is_valid():
            form.save()
            logger.info(
                "Inventory stock edited: pharmacy='%s', medicine='%s', quantity=%d",
                pharmacy.pharmacy_name, inventory_item.medicine.medicine_name, inventory_item.quantity
            )
            messages.success(
                request,
                f"Updated {inventory_item.medicine.medicine_name} stock to {inventory_item.quantity} units ({inventory_item.get_availability_status_display()})."
            )
            return redirect('inventory_list')
    else:
        form = InventoryEditForm(instance=inventory_item)

    return render(request, 'inventory/edit.html', {
        'form': form,
        'inventory_item': inventory_item,
        'pharmacy': pharmacy,
    })


@pharmacy_required
def inventory_delete_view(request, pk):
    """Prompts and executes inventory item deletion with ownership verification."""
    pharmacy = get_pharmacy_for_user(request.user)
    blocked = _revoked_redirect(request, pharmacy)
    if blocked:
        return blocked
    inventory_item = get_object_or_404(
        Inventory.objects.select_related('medicine'),
        pk=pk,
        pharmacy=pharmacy
    )

    if request.method == 'POST':
        # F6: pending requests for a medicine the pharmacy no longer lists are cancelled.
        with transaction.atomic():
            cancelled = cancel_pending_requests_for_medicine(pharmacy, inventory_item.medicine)
            _, med_name = delete_inventory_item(pharmacy, pk)
        msg = f"Removed '{med_name}' from pharmacy inventory."
        if cancelled:
            msg += f" {cancelled} pending request(s) for it were cancelled and the customers notified."
        messages.success(request, msg)
        return redirect('inventory_list')

    return render(request, 'inventory/delete_confirm.html', {
        'inventory_item': inventory_item,
        'pharmacy': pharmacy,
    })


# Item 20: only these filter/sort keys are carried back to the list (no open redirect).
LIST_QUERY_KEYS = ('q', 'status', 'sort', 'page')


def _inventory_list_url(next_qs):
    """Builds reverse('inventory_list') + '?' + the allowed list filters, never another URL."""
    given = QueryDict(next_qs or '')
    kept = QueryDict(mutable=True)
    for key in LIST_QUERY_KEYS:
        if given.get(key):
            kept[key] = given.get(key)
    url = reverse('inventory_list')
    return url + '?' + kept.urlencode() if kept else url


@pharmacy_required
@require_POST
def inventory_quick_update_view(request, pk):
    """Item 20: the '-1', '+1' and 'Out of stock' buttons in the inventory list."""
    pharmacy = get_pharmacy_for_user(request.user)
    blocked = _revoked_redirect(request, pharmacy)
    if blocked:
        return blocked
    action = request.POST.get('action', '')
    if action not in QUICK_ACTIONS:
        messages.error(request, "Unknown stock action.")
        return redirect('inventory_list')
    item = quick_update_stock(pharmacy, pk, action)
    messages.success(
        request,
        f"{item.medicine.medicine_name}: stock set to {item.quantity} units ({item.get_availability_status_display()})."
    )
    return redirect(_inventory_list_url(request.POST.get('next_qs', '')))


@pharmacy_required
def inventory_upload_view(request):
    """Item 22: upload a CSV stock file. All rows are imported, or none if any row has a problem."""
    pharmacy = get_pharmacy_for_user(request.user)
    if not pharmacy:
        messages.error(request, "You must have a registered pharmacy to manage inventory.")
        return redirect('dashboard')
    blocked = _revoked_redirect(request, pharmacy)
    if blocked:
        return blocked

    errors = []
    if request.method == 'POST':
        form = StockUploadForm(request.POST, request.FILES)
        if form.is_valid():
            created, updated, errors = import_stock_csv(pharmacy, form.cleaned_data['csv_file'])
            if not errors:
                messages.success(request, f"Imported {created + updated} rows ({created} new, {updated} updated).")
                return redirect('inventory_list')
            messages.error(request, "Nothing was imported. Fix the rows below and upload the file again.")
    else:
        form = StockUploadForm()

    return render(request, 'inventory/upload.html', {
        'form': form,
        'pharmacy': pharmacy,
        'errors': errors,
        'columns': ','.join(CSV_COLUMNS),
    })


@pharmacy_required
def inventory_upload_template_view(request):
    """Item 22: a sample CSV with the header and two catalogue rows."""
    return csv_response('medifind-stock-sample.csv', CSV_COLUMNS, sample_csv_rows())


@customer_required
def report_stock_view(request, pk):
    """v3 feature 5: a customer reports that the shown stock of one row is wrong."""
    item = get_object_or_404(
        Inventory.objects.not_expired().select_related('medicine', 'pharmacy__owner'),
        pk=pk, pharmacy__is_approved=True, medicine__is_active=True,
    )
    back_url = reverse('pharmacy_detail', args=[item.pharmacy_id])
    if not request.user.is_customer:
        messages.error(request, "Only customer accounts can report stock.")
        return redirect(back_url)
    if request.method == 'POST':
        form = StockReportForm(request.POST)
        if form.is_valid():
            try:
                report_wrong_stock(request.user, item, form.cleaned_data['reason'], form.cleaned_data.get('note', ''))
            except ValidationError as e:
                messages.info(request, " ".join(e.messages))
            else:
                messages.success(request, "Thank you. The pharmacy and the MediFind team were told.")
            return redirect(back_url)
    else:
        form = StockReportForm()
    return render(request, 'inventory/report.html', {'form': form, 'item': item})


@admin_required
def admin_stock_reports_view(request):
    """v3 feature 5: all stock reports for the admin, open ones first."""
    show = request.GET.get('show', 'open')
    reports = StockReport.objects.select_related('inventory__medicine', 'inventory__pharmacy', 'reporter')
    if show != 'all':
        show = 'open'
        reports = reports.filter(is_resolved=False)
    paginator = Paginator(reports, 20)
    try:
        page_obj = paginator.page(request.GET.get('page', 1))
    except PageNotAnInteger:
        page_obj = paginator.page(1)
    except EmptyPage:
        page_obj = paginator.page(paginator.num_pages)
    return render(request, 'inventory/admin_reports.html', {
        'reports': page_obj,
        'page_obj': page_obj,
        'show': show,
        'open_count': StockReport.objects.filter(is_resolved=False).count(),
    })


@admin_required
@require_POST
def admin_resolve_stock_report_view(request, pk):
    """v3 feature 5: mark one report as checked."""
    if resolve_stock_report(pk, request.user):
        messages.success(request, f"Report #{pk} marked as checked.")
    else:
        messages.info(request, f"Report #{pk} was already checked.")
    return redirect('admin_stock_reports')
