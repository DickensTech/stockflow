from django.contrib import messages
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, F, FloatField, Q, Sum
from django.db.models.functions import Coalesce
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .forms import CategoryForm, ProductForm, StockMovementForm, SupplierForm
from .models import Category, Product, StockMovement, Supplier
from .services import (
    apply_stock_movement,
    build_movements_csv,
    build_products_csv,
    get_inventory_summary,
)

SORT_OPTIONS = {
    'name': 'name',
    '-name': '-name',
    'sku': 'sku',
    'price': 'price',
    '-price': '-price',
    'quantity': 'quantity',
    '-quantity': '-quantity',
    '-updated': '-updated_at',
    'value': 'computed_value',
    '-value': '-computed_value',
}


def _filter_products(request):
    """Apply shared search, filter, and sort parameters to the Product queryset."""
    qs = (
        Product.objects.select_related('category', 'supplier_ref')
        .annotate(computed_value=F('price') * F('quantity'))
    )

    q = request.GET.get('q', '').strip()
    if q:
        qs = qs.filter(
            Q(name__icontains=q)
            | Q(sku__icontains=q)
            | Q(supplier__icontains=q)
            | Q(location__icontains=q)
            | Q(description__icontains=q)
        )

    category_param = request.GET.get('category', '').strip()
    if category_param == 'uncategorized':
        qs = qs.filter(category__isnull=True)
    elif category_param.isdigit():
        qs = qs.filter(category_id=int(category_param))

    supplier_param = request.GET.get('supplier', '').strip()
    if supplier_param.isdigit():
        qs = qs.filter(supplier_ref_id=int(supplier_param))

    status = request.GET.get('status', '').strip()
    if status == 'inactive':
        qs = qs.filter(is_active=False)
    elif status == 'all':
        pass
    else:
        qs = qs.filter(is_active=True)
        if status == 'out_of_stock':
            qs = qs.filter(quantity=0)
        elif status == 'low_stock':
            qs = qs.filter(quantity__gt=0, quantity__lte=F('reorder_level'))
        elif status == 'in_stock':
            qs = qs.filter(quantity__gt=F('reorder_level'))

    sort_key = request.GET.get('sort', 'name').strip()
    order_field = SORT_OPTIONS.get(sort_key, 'name')
    qs = qs.order_by(order_field, 'product_id')

    return qs, {
        'q': q,
        'category': category_param,
        'supplier': supplier_param,
        'status': status,
        'sort': sort_key if sort_key in SORT_OPTIONS else 'name',
    }


def home_view(request):
    """Inventory command-center dashboard with KPIs, alerts, and recent activity."""
    summary = get_inventory_summary()
    return render(request, 'invApp/home.html', summary)


def product_list_view(request):
    """Searchable, filterable, sortable, paginated inventory catalog."""
    queryset, filters = _filter_products(request)

    filtered_totals = queryset.aggregate(
        total_count=Count('product_id'),
        total_units=Coalesce(Sum('quantity'), 0),
        total_value=Coalesce(Sum(F('price') * F('quantity'), output_field=FloatField()), 0.0),
    )

    paginator = Paginator(queryset, 15)
    page_obj = paginator.get_page(request.GET.get('page'))

    query_params = request.GET.copy()
    query_params.pop('page', None)

    context = {
        'products': page_obj,
        'page_obj': page_obj,
        'filters': filters,
        'query_string': query_params.urlencode(),
        'categories': Category.objects.all(),
        'suppliers': Supplier.objects.all(),
        'filtered_totals': filtered_totals,
    }
    return render(request, 'invApp/product_list.html', context)


def product_detail_view(request, product_id):
    """Detailed product view with inline stock adjustment and movement ledger."""
    product = get_object_or_404(
        Product.objects.select_related('category', 'supplier_ref'),
        product_id=product_id,
    )
    movements = product.movements.all()[:25]
    quick_form = StockMovementForm(
        initial={'product': product, 'movement_type': StockMovement.MOVEMENT_IN}
    )
    return render(
        request,
        'invApp/product_detail.html',
        {
            'product': product,
            'movements': movements,
            'quick_form': quick_form,
        },
    )


def product_create_view(request):
    """Create a new product SKU and record initial stock if quantity > 0."""
    form = ProductForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            product = form.save()
            if product.quantity > 0:
                unit_price = product.cost_price if product.cost_price > 0 else product.price
                StockMovement.objects.create(
                    product=product,
                    movement_type=StockMovement.MOVEMENT_IN,
                    quantity_change=product.quantity,
                    previous_quantity=0,
                    new_quantity=product.quantity,
                    unit_price=unit_price,
                    reference='INITIAL',
                    notes='Initial stock recorded on product creation.',
                )
        messages.success(request, f'Product "{product.name}" ({product.sku}) created successfully.')
        return redirect('product_list')

    return render(
        request,
        'invApp/product_form.html',
        {
            'form': form,
            'is_edit': False,
            'suppliers': Supplier.objects.all(),
        },
    )


def product_update_view(request, product_id):
    """Update an existing product and log any direct stock count change."""
    product = get_object_or_404(Product, product_id=product_id)
    previous_quantity = product.quantity
    form = ProductForm(request.POST or None, instance=product)
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            updated_product = form.save()
            delta = updated_product.quantity - previous_quantity
            if delta != 0:
                unit_price = (
                    updated_product.cost_price
                    if updated_product.cost_price > 0
                    else updated_product.price
                )
                StockMovement.objects.create(
                    product=updated_product,
                    movement_type=StockMovement.MOVEMENT_ADJUST,
                    quantity_change=delta,
                    previous_quantity=previous_quantity,
                    new_quantity=updated_product.quantity,
                    unit_price=unit_price,
                    reference='PRODUCT-EDIT',
                    notes='Quantity modified via product edit form.',
                )
        messages.success(request, f'Product "{updated_product.name}" updated successfully.')
        return redirect('product_list')

    return render(
        request,
        'invApp/product_form.html',
        {
            'form': form,
            'product': product,
            'is_edit': True,
            'suppliers': Supplier.objects.all(),
        },
    )


def product_delete_view(request, product_id):
    """Confirm and permanently delete a product."""
    product = get_object_or_404(Product, product_id=product_id)
    if request.method == 'POST':
        name = product.name
        product.delete()
        messages.success(request, f'Product "{name}" was deleted.')
        return redirect('product_list')

    return render(request, 'invApp/product_confirm_delete.html', {'product': product})


@require_POST
def product_toggle_active_view(request, product_id):
    """Archive or restore a product without deleting its movement history."""
    product = get_object_or_404(Product, product_id=product_id)
    product.is_active = not product.is_active
    product.save(update_fields=['is_active', 'updated_at'])
    state_label = 'restored to active catalog' if product.is_active else 'archived'
    messages.info(request, f'"{product.name}" has been {state_label}.')
    return redirect('product_detail', product_id=product.product_id)


def stock_movement_list_view(request):
    """Filterable, paginated audit trail of all inventory stock movements."""
    qs = StockMovement.objects.select_related('product')

    q = request.GET.get('q', '').strip()
    if q:
        qs = qs.filter(
            Q(product__name__icontains=q)
            | Q(product__sku__icontains=q)
            | Q(reference__icontains=q)
            | Q(notes__icontains=q)
        )

    movement_type = request.GET.get('type', '').strip()
    if movement_type in (
        StockMovement.MOVEMENT_IN,
        StockMovement.MOVEMENT_OUT,
        StockMovement.MOVEMENT_ADJUST,
    ):
        qs = qs.filter(movement_type=movement_type)

    paginator = Paginator(qs, 20)
    page_obj = paginator.get_page(request.GET.get('page'))

    query_params = request.GET.copy()
    query_params.pop('page', None)

    return render(
        request,
        'invApp/movement_list.html',
        {
            'movements': page_obj,
            'page_obj': page_obj,
            'q': q,
            'movement_type': movement_type,
            'query_string': query_params.urlencode(),
            'movement_types': StockMovement.MOVEMENT_TYPES,
        },
    )


def stock_adjustment_view(request, product_id=None):
    """Record a Stock In, Stock Out, or Inventory Adjustment transaction."""
    selected_product = None
    initial = {}
    if product_id is not None:
        selected_product = get_object_or_404(Product, product_id=product_id)
        initial['product'] = selected_product

    preselected_type = request.GET.get('type', '').strip()
    if preselected_type in (
        StockMovement.MOVEMENT_IN,
        StockMovement.MOVEMENT_OUT,
        StockMovement.MOVEMENT_ADJUST,
    ):
        initial['movement_type'] = preselected_type

    form = StockMovementForm(request.POST or None, initial=initial)
    if request.method == 'POST' and form.is_valid():
        data = form.cleaned_data
        try:
            movement = apply_stock_movement(
                product=data['product'],
                movement_type=data['movement_type'],
                quantity=data['quantity'],
                reference=data['reference'],
                notes=data['notes'],
            )
        except ValueError as exc:
            form.add_error(None, str(exc))
        else:
            messages.success(
                request,
                f'Recorded {movement.get_movement_type_display()} for '
                f'"{movement.product.name}". New stock: {movement.new_quantity}.',
            )
            return redirect('product_detail', product_id=movement.product.product_id)

    return render(
        request,
        'invApp/stock_adjustment_form.html',
        {
            'form': form,
            'selected_product': selected_product,
        },
    )


def category_list_view(request):
    """List categories with product and stock unit aggregates."""
    categories = Category.objects.annotate(
        product_count=Count('products', filter=Q(products__is_active=True)),
        total_units=Coalesce(Sum('products__quantity', filter=Q(products__is_active=True)), 0),
    )
    return render(request, 'invApp/category_list.html', {'categories': categories})


def category_create_view(request):
    """Create a new product category."""
    form = CategoryForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        category = form.save()
        messages.success(request, f'Category "{category.name}" created.')
        return redirect('category_list')
    return render(request, 'invApp/category_form.html', {'form': form, 'is_edit': False})


def category_update_view(request, category_id):
    """Update an existing category."""
    category = get_object_or_404(Category, pk=category_id)
    form = CategoryForm(request.POST or None, instance=category)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, f'Category "{category.name}" updated.')
        return redirect('category_list')
    return render(
        request,
        'invApp/category_form.html',
        {'form': form, 'category': category, 'is_edit': True},
    )


def category_delete_view(request, category_id):
    """Delete a category (products become uncategorized)."""
    category = get_object_or_404(Category, pk=category_id)
    if request.method == 'POST':
        name = category.name
        category.delete()
        messages.success(request, f'Category "{name}" deleted.')
        return redirect('category_list')
    return render(request, 'invApp/category_confirm_delete.html', {'category': category})


def supplier_list_view(request):
    """List suppliers with active SKU count and total units supplied."""
    suppliers = Supplier.objects.annotate(
        product_count=Count('products', filter=Q(products__is_active=True)),
        total_units=Coalesce(Sum('products__quantity', filter=Q(products__is_active=True)), 0),
    )
    return render(request, 'invApp/supplier_list.html', {'suppliers': suppliers})


def supplier_detail_view(request, supplier_id):
    """Supplier profile and associated product inventory."""
    supplier = get_object_or_404(Supplier, pk=supplier_id)
    products = supplier.products.select_related('category').all()
    totals = products.filter(is_active=True).aggregate(
        total_units=Coalesce(Sum('quantity'), 0),
        total_value=Coalesce(Sum(F('price') * F('quantity'), output_field=FloatField()), 0.0),
    )
    return render(
        request,
        'invApp/supplier_detail.html',
        {'supplier': supplier, 'products': products, 'totals': totals},
    )


def supplier_create_view(request):
    """Create a new supplier directory entry."""
    form = SupplierForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        supplier = form.save()
        messages.success(request, f'Supplier "{supplier.name}" created.')
        return redirect('supplier_list')
    return render(request, 'invApp/supplier_form.html', {'form': form, 'is_edit': False})


def supplier_update_view(request, supplier_id):
    """Update supplier contact details."""
    supplier = get_object_or_404(Supplier, pk=supplier_id)
    form = SupplierForm(request.POST or None, instance=supplier)
    if request.method == 'POST' and form.is_valid():
        updated = form.save()
        # Sync denormalized supplier display string on linked products.
        updated.products.update(supplier=updated.name[:100])
        messages.success(request, f'Supplier "{updated.name}" updated.')
        return redirect('supplier_detail', supplier_id=updated.id)
    return render(
        request,
        'invApp/supplier_form.html',
        {'form': form, 'supplier': supplier, 'is_edit': True},
    )


def supplier_delete_view(request, supplier_id):
    """Delete a supplier entry."""
    supplier = get_object_or_404(Supplier, pk=supplier_id)
    if request.method == 'POST':
        name = supplier.name
        supplier.delete()
        messages.success(request, f'Supplier "{name}" deleted.')
        return redirect('supplier_list')
    return render(request, 'invApp/supplier_confirm_delete.html', {'supplier': supplier})


def reports_view(request):
    """Inventory valuation, reorder recommendations, and supplier exposure reports."""
    summary = get_inventory_summary()
    reorder_candidates = list(summary['out_of_stock_products']) + list(summary['low_stock_products'])
    estimated_restock_cost = round(
        sum(
            p.suggested_reorder_qty * (p.cost_price if p.cost_price > 0 else p.price)
            for p in reorder_candidates
        ),
        2,
    )

    supplier_breakdown = (
        Supplier.objects.annotate(
            product_count=Count('products', filter=Q(products__is_active=True)),
            total_units=Coalesce(Sum('products__quantity', filter=Q(products__is_active=True)), 0),
            retail_value=Coalesce(
                Sum(
                    F('products__price') * F('products__quantity'),
                    filter=Q(products__is_active=True),
                    output_field=FloatField(),
                ),
                0.0,
            ),
        )
        .filter(product_count__gt=0)
        .order_by('-retail_value')
    )

    context = {
        **summary,
        'reorder_candidates': reorder_candidates,
        'estimated_restock_cost': estimated_restock_cost,
        'supplier_breakdown': supplier_breakdown,
    }
    return render(request, 'invApp/reports.html', context)


def export_products_csv_view(request):
    """Export filtered products as a downloadable CSV spreadsheet."""
    queryset, _ = _filter_products(request)
    return build_products_csv(queryset)


def export_movements_csv_view(request):
    """Export stock movements as a downloadable CSV spreadsheet."""
    qs = StockMovement.objects.select_related('product')
    movement_type = request.GET.get('type', '').strip()
    if movement_type in (
        StockMovement.MOVEMENT_IN,
        StockMovement.MOVEMENT_OUT,
        StockMovement.MOVEMENT_ADJUST,
    ):
        qs = qs.filter(movement_type=movement_type)
    return build_movements_csv(qs)


def api_summary_view(request):
    """JSON summary endpoint for inventory KPIs."""
    summary = get_inventory_summary()
    return JsonResponse({
        'total_products': summary['total_products'],
        'inactive_products': summary['inactive_products'],
        'total_units': summary['total_units'],
        'total_retail_value': summary['total_retail_value'],
        'total_cost_value': summary['total_cost_value'],
        'potential_profit': summary['potential_profit'],
        'in_stock_count': summary['in_stock_count'],
        'low_stock_count': summary['low_stock_count'],
        'out_of_stock_count': summary['out_of_stock_count'],
        'categories': summary['category_breakdown'],
    })


def api_product_list_view(request):
    """JSON list endpoint supporting the same search/filter/sort parameters."""
    queryset, _ = _filter_products(request)
    data = [
        {
            'product_id': p.product_id,
            'sku': p.sku,
            'name': p.name,
            'category': p.category.name if p.category else None,
            'supplier': p.supplier,
            'location': p.location,
            'price': p.price,
            'cost_price': p.cost_price,
            'quantity': p.quantity,
            'reorder_level': p.reorder_level,
            'stock_value': p.stock_value,
            'status': p.stock_status,
            'is_active': p.is_active,
        }
        for p in queryset[:200]
    ]
    return JsonResponse({'count': len(data), 'results': data})


def api_product_detail_view(request, product_id):
    """JSON detail endpoint for a single product and its recent movements."""
    product = get_object_or_404(
        Product.objects.select_related('category', 'supplier_ref'),
        product_id=product_id,
    )
    movements = [
        {
            'id': m.id,
            'movement_type': m.movement_type,
            'quantity_change': m.quantity_change,
            'previous_quantity': m.previous_quantity,
            'new_quantity': m.new_quantity,
            'reference': m.reference,
            'notes': m.notes,
            'created_at': m.created_at.isoformat(),
        }
        for m in product.movements.all()[:20]
    ]
    return JsonResponse({
        'product_id': product.product_id,
        'sku': product.sku,
        'name': product.name,
        'category': product.category.name if product.category else None,
        'description': product.description,
        'supplier': product.supplier,
        'location': product.location,
        'price': product.price,
        'cost_price': product.cost_price,
        'quantity': product.quantity,
        'reorder_level': product.reorder_level,
        'stock_value': product.stock_value,
        'status': product.stock_status,
        'is_active': product.is_active,
        'movements': movements,
    })
