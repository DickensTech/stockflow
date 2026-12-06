import csv
from django.db import transaction
from django.db.models import Count, F, FloatField, Sum
from django.db.models.functions import Coalesce
from django.http import HttpResponse

from .models import Category, Product, StockMovement


def apply_stock_movement(product, movement_type, quantity, reference='', notes=''):
    """Atomically update product stock and record an immutable StockMovement."""
    if quantity is None or quantity < 0:
        raise ValueError('Quantity must be zero or greater.')

    with transaction.atomic():
        locked_product = Product.objects.select_for_update().get(pk=product.pk)
        previous_qty = locked_product.quantity

        if movement_type == StockMovement.MOVEMENT_IN:
            if quantity <= 0:
                raise ValueError('Restock quantity must be greater than zero.')
            new_qty = previous_qty + quantity
            delta = quantity
        elif movement_type == StockMovement.MOVEMENT_OUT:
            if quantity <= 0:
                raise ValueError('Issue quantity must be greater than zero.')
            if quantity > previous_qty:
                raise ValueError(
                    f'Insufficient stock for {locked_product.name}: '
                    f'requested {quantity}, available {previous_qty}.'
                )
            new_qty = previous_qty - quantity
            delta = -quantity
        elif movement_type == StockMovement.MOVEMENT_ADJUST:
            new_qty = quantity
            delta = new_qty - previous_qty
        else:
            raise ValueError(f'Unsupported movement type: {movement_type}')

        locked_product.quantity = new_qty
        locked_product.save(update_fields=['quantity', 'updated_at'])

        unit_price = locked_product.cost_price if locked_product.cost_price > 0 else locked_product.price
        movement = StockMovement.objects.create(
            product=locked_product,
            movement_type=movement_type,
            quantity_change=delta,
            previous_quantity=previous_qty,
            new_quantity=new_qty,
            unit_price=unit_price,
            reference=reference.strip(),
            notes=notes.strip(),
        )
        return movement


def get_inventory_summary():
    """Compute real-time inventory KPIs, alerts, and category breakdowns."""
    active_products = Product.objects.filter(is_active=True).select_related('category', 'supplier_ref')
    inactive_count = Product.objects.filter(is_active=False).count()

    aggregates = active_products.aggregate(
        total_products=Count('product_id'),
        total_units=Coalesce(Sum('quantity'), 0),
        total_retail_value=Coalesce(
            Sum(F('price') * F('quantity'), output_field=FloatField()),
            0.0,
        ),
        total_cost_value=Coalesce(
            Sum(F('cost_price') * F('quantity'), output_field=FloatField()),
            0.0,
        ),
    )

    out_of_stock_products = active_products.filter(quantity=0).order_by('name')
    low_stock_products = active_products.filter(
        quantity__gt=0,
        quantity__lte=F('reorder_level'),
    ).order_by('quantity', 'name')

    total_products = aggregates['total_products'] or 0
    out_of_stock_count = out_of_stock_products.count()
    low_stock_count = low_stock_products.count()
    in_stock_count = max(total_products - out_of_stock_count - low_stock_count, 0)

    total_retail_value = round(aggregates['total_retail_value'] or 0.0, 2)
    total_cost_value = round(aggregates['total_cost_value'] or 0.0, 2)
    potential_profit = round(total_retail_value - total_cost_value, 2)

    category_rows = []
    for category in Category.objects.all():
        cat_agg = active_products.filter(category=category).aggregate(
            product_count=Count('product_id'),
            units=Coalesce(Sum('quantity'), 0),
            retail_value=Coalesce(
                Sum(F('price') * F('quantity'), output_field=FloatField()),
                0.0,
            ),
        )
        if cat_agg['product_count']:
            retail_val = round(cat_agg['retail_value'] or 0.0, 2)
            share_pct = round((retail_val / total_retail_value) * 100, 1) if total_retail_value else 0.0
            category_rows.append({
                'id': category.id,
                'name': category.name,
                'product_count': cat_agg['product_count'],
                'units': cat_agg['units'],
                'retail_value': retail_val,
                'share_pct': share_pct,
            })

    uncat_agg = active_products.filter(category__isnull=True).aggregate(
        product_count=Count('product_id'),
        units=Coalesce(Sum('quantity'), 0),
        retail_value=Coalesce(
            Sum(F('price') * F('quantity'), output_field=FloatField()),
            0.0,
        ),
    )
    if uncat_agg['product_count']:
        retail_val = round(uncat_agg['retail_value'] or 0.0, 2)
        share_pct = round((retail_val / total_retail_value) * 100, 1) if total_retail_value else 0.0
        category_rows.append({
            'id': None,
            'name': 'Uncategorized',
            'product_count': uncat_agg['product_count'],
            'units': uncat_agg['units'],
            'retail_value': retail_val,
            'share_pct': share_pct,
        })

    category_rows.sort(key=lambda r: r['retail_value'], reverse=True)

    return {
        'total_products': total_products,
        'inactive_products': inactive_count,
        'total_units': aggregates['total_units'] or 0,
        'total_retail_value': total_retail_value,
        'total_cost_value': total_cost_value,
        'potential_profit': potential_profit,
        'out_of_stock_products': out_of_stock_products,
        'low_stock_products': low_stock_products,
        'out_of_stock_count': out_of_stock_count,
        'low_stock_count': low_stock_count,
        'in_stock_count': in_stock_count,
        'category_breakdown': category_rows,
        'recent_movements': StockMovement.objects.select_related('product')[:10],
    }


def csv_safe(value):
    """Neutralize spreadsheet formula injection characters in CSV exports."""
    if value is None:
        return ''
    text = str(value)
    if text and text[0] in ('=', '+', '-', '@', '\t', '\r'):
        return f"'{text}"
    return text


def build_products_csv(queryset):
    """Build an HttpResponse containing an inventory CSV export."""
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="inventory_products.csv"'

    writer = csv.writer(response)
    writer.writerow([
        'Product ID',
        'SKU',
        'Name',
        'Category',
        'Supplier',
        'Location',
        'Cost Price',
        'Selling Price',
        'Quantity',
        'Reorder Level',
        'Stock Value',
        'Status',
        'Description',
    ])

    for product in queryset.select_related('category'):
        writer.writerow([
            product.product_id,
            csv_safe(product.sku),
            csv_safe(product.name),
            csv_safe(product.category.name if product.category else 'Uncategorized'),
            csv_safe(product.supplier),
            csv_safe(product.location),
            f'{product.cost_price:.2f}',
            f'{product.price:.2f}',
            product.quantity,
            product.reorder_level,
            f'{product.stock_value:.2f}',
            product.stock_status_label,
            csv_safe(product.description),
        ])
    return response


def build_movements_csv(queryset):
    """Build an HttpResponse containing a stock movement ledger CSV export."""
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="stock_movements.csv"'

    writer = csv.writer(response)
    writer.writerow([
        'Timestamp',
        'SKU',
        'Product Name',
        'Movement Type',
        'Quantity Change',
        'Previous Quantity',
        'New Quantity',
        'Unit Price',
        'Reference',
        'Notes',
    ])

    for move in queryset.select_related('product'):
        writer.writerow([
            move.created_at.strftime('%Y-%m-%d %H:%M:%S'),
            csv_safe(move.product.sku),
            csv_safe(move.product.name),
            csv_safe(move.get_movement_type_display()),
            move.quantity_change,
            move.previous_quantity,
            move.new_quantity,
            f'{move.unit_price:.2f}',
            csv_safe(move.reference),
            csv_safe(move.notes),
        ])
    return response
