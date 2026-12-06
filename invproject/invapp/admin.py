from django.contrib import admin

from .models import Category, Product, StockMovement, Supplier


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'description', 'created_at')
    search_fields = ('name', 'description')


@admin.register(Supplier)
class SupplierAdmin(admin.ModelAdmin):
    list_display = ('name', 'contact_name', 'email', 'phone', 'created_at')
    search_fields = ('name', 'contact_name', 'email', 'phone')


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = (
        'product_id',
        'sku',
        'name',
        'category',
        'price',
        'quantity',
        'reorder_level',
        'supplier',
        'is_active',
        'updated_at',
    )
    list_filter = ('is_active', 'category', 'supplier_ref')
    search_fields = ('name', 'sku', 'supplier', 'location', 'description')
    readonly_fields = ('created_at', 'updated_at')
    list_select_related = ('category', 'supplier_ref')


@admin.register(StockMovement)
class StockMovementAdmin(admin.ModelAdmin):
    list_display = (
        'created_at',
        'product',
        'movement_type',
        'quantity_change',
        'previous_quantity',
        'new_quantity',
        'reference',
    )
    list_filter = ('movement_type', 'created_at')
    search_fields = ('product__name', 'product__sku', 'reference', 'notes')
    readonly_fields = (
        'product',
        'movement_type',
        'quantity_change',
        'previous_quantity',
        'new_quantity',
        'unit_price',
        'reference',
        'notes',
        'created_at',
    )
    list_select_related = ('product',)
