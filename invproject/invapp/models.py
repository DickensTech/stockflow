from django.core.validators import MinValueValidator
from django.db import models


class Category(models.Model):
    """Product grouping for inventory organization and reporting."""

    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name']
        verbose_name_plural = 'Categories'

    def __str__(self):
        return self.name


class Supplier(models.Model):
    """Vendor/supplier directory entry linked to inventory products."""

    name = models.CharField(max_length=150, unique=True)
    contact_name = models.CharField(max_length=100, blank=True, default='')
    email = models.EmailField(blank=True, default='')
    phone = models.CharField(max_length=30, blank=True, default='')
    address = models.TextField(blank=True, default='')
    notes = models.TextField(blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name


class Product(models.Model):
    """Core inventory SKU item with pricing, stock thresholds, and metadata."""

    product_id = models.AutoField(primary_key=True)
    name = models.CharField(max_length=100)
    sku = models.CharField(max_length=100, unique=True)
    category = models.ForeignKey(
        Category,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='products',
    )
    description = models.TextField(blank=True, default='')
    price = models.FloatField(validators=[MinValueValidator(0.0)])
    cost_price = models.FloatField(
        default=0.0,
        blank=True,
        validators=[MinValueValidator(0.0)],
    )
    quantity = models.PositiveIntegerField(default=0)
    reorder_level = models.PositiveIntegerField(default=10)
    supplier = models.CharField(max_length=100)
    supplier_ref = models.ForeignKey(
        Supplier,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='products',
    )
    location = models.CharField(max_length=100, blank=True, default='')
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name', 'product_id']

    def save(self, *args, **kwargs):
        # Keep the legacy string supplier field and normalized Supplier table in sync.
        if self.supplier_ref and not self.supplier:
            self.supplier = self.supplier_ref.name[:100]
        elif self.supplier and not self.supplier_ref:
            cleaned_name = self.supplier.strip()
            if cleaned_name:
                existing = Supplier.objects.filter(name__iexact=cleaned_name).first()
                if existing is None:
                    existing = Supplier.objects.create(name=cleaned_name)
                self.supplier_ref = existing
                self.supplier = existing.name[:100]
        super().save(*args, **kwargs)

    @property
    def stock_value(self):
        return round(self.price * self.quantity, 2)

    @property
    def cost_value(self):
        return round(self.cost_price * self.quantity, 2)

    @property
    def unit_margin(self):
        return round(self.price - self.cost_price, 2)

    @property
    def profit_margin_pct(self):
        if not self.price:
            return 0.0
        return round(((self.price - self.cost_price) / self.price) * 100, 1)

    @property
    def stock_status(self):
        if not self.is_active:
            return 'inactive'
        if self.quantity == 0:
            return 'out_of_stock'
        if self.quantity <= self.reorder_level:
            return 'low_stock'
        return 'in_stock'

    @property
    def stock_status_label(self):
        labels = {
            'inactive': 'Archived',
            'out_of_stock': 'Out of Stock',
            'low_stock': 'Low Stock',
            'in_stock': 'In Stock',
        }
        return labels[self.stock_status]

    @property
    def suggested_reorder_qty(self):
        target = max(self.reorder_level * 2, 10)
        return max(target - self.quantity, 0)

    def __str__(self):
        return f"{self.name} ({self.sku})"


class StockMovement(models.Model):
    """Immutable audit trail of stock additions, deductions, and adjustments."""

    MOVEMENT_IN = 'IN'
    MOVEMENT_OUT = 'OUT'
    MOVEMENT_ADJUST = 'ADJUST'

    MOVEMENT_TYPES = [
        (MOVEMENT_IN, 'Stock In (Restock)'),
        (MOVEMENT_OUT, 'Stock Out (Issue / Sale)'),
        (MOVEMENT_ADJUST, 'Inventory Adjustment'),
    ]

    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name='movements',
    )
    movement_type = models.CharField(max_length=20, choices=MOVEMENT_TYPES)
    quantity_change = models.IntegerField()
    previous_quantity = models.PositiveIntegerField()
    new_quantity = models.PositiveIntegerField()
    unit_price = models.FloatField(default=0.0)
    reference = models.CharField(max_length=100, blank=True, default='')
    notes = models.TextField(blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at', '-id']

    @property
    def total_value(self):
        return round(abs(self.quantity_change) * self.unit_price, 2)

    def __str__(self):
        sign = '+' if self.quantity_change > 0 else ''
        return f"{self.product.sku}: {sign}{self.quantity_change} ({self.get_movement_type_display()})"
