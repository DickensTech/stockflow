from django import forms

from .models import Category, Product, StockMovement, Supplier


class ProductForm(forms.ModelForm):
    """Create/update form for inventory products with safe defaults for optional fields."""

    cost_price = forms.FloatField(
        required=False,
        min_value=0.0,
        initial=0.0,
        label='Cost Price ($)',
        widget=forms.NumberInput(
            attrs={'placeholder': '0.00', 'step': '0.01', 'min': '0', 'class': 'form-control'}
        ),
    )
    reorder_level = forms.IntegerField(
        required=False,
        min_value=0,
        initial=10,
        label='Reorder Level',
        widget=forms.NumberInput(
            attrs={'placeholder': '10', 'min': '0', 'class': 'form-control'}
        ),
    )

    class Meta:
        model = Product
        fields = [
            'name',
            'sku',
            'category',
            'description',
            'price',
            'cost_price',
            'quantity',
            'reorder_level',
            'supplier',
            'location',
        ]
        labels = {
            'name': 'Product Name',
            'sku': 'SKU',
            'category': 'Category',
            'description': 'Description',
            'price': 'Selling Price ($)',
            'quantity': 'Quantity on Hand',
            'supplier': 'Supplier',
            'location': 'Storage Location / Bin',
        }
        widgets = {
            'name': forms.TextInput(attrs={'placeholder': 'e.g. Ergonomic Desk Lamp', 'class': 'form-control'}),
            'sku': forms.TextInput(attrs={'placeholder': 'e.g. LAMP-001', 'class': 'form-control'}),
            'category': forms.Select(attrs={'class': 'form-select form-control'}),
            'description': forms.Textarea(
                attrs={'placeholder': 'Optional product specifications or notes...', 'rows': 3, 'class': 'form-control'}
            ),
            'price': forms.NumberInput(
                attrs={'placeholder': '0.00', 'step': '0.01', 'min': '0', 'class': 'form-control'}
            ),
            'quantity': forms.NumberInput(
                attrs={'placeholder': '0', 'min': '0', 'class': 'form-control'}
            ),
            'supplier': forms.TextInput(
                attrs={'placeholder': 'Enter or select supplier name', 'list': 'supplier-options', 'class': 'form-control'}
            ),
            'location': forms.TextInput(
                attrs={'placeholder': 'e.g. Warehouse A - Shelf B2', 'class': 'form-control'}
            ),
        }

    def clean_sku(self):
        return self.cleaned_data['sku'].strip()

    def clean_cost_price(self):
        value = self.cleaned_data.get('cost_price')
        return 0.0 if value is None else value

    def clean_reorder_level(self):
        value = self.cleaned_data.get('reorder_level')
        return 10 if value is None else value


class StockMovementForm(forms.Form):
    """Form for recording Stock In, Stock Out, or Inventory Adjustment events."""

    product = forms.ModelChoiceField(
        queryset=Product.objects.filter(is_active=True).order_by('name'),
        widget=forms.Select(attrs={'class': 'form-select form-control'}),
    )
    movement_type = forms.ChoiceField(
        choices=StockMovement.MOVEMENT_TYPES,
        widget=forms.Select(attrs={'class': 'form-select form-control'}),
    )
    quantity = forms.IntegerField(
        min_value=0,
        help_text='For Stock In/Out, enter units moved. For Adjustment, enter the new total count.',
        widget=forms.NumberInput(attrs={'placeholder': 'Enter quantity', 'min': '0', 'class': 'form-control'}),
    )
    reference = forms.CharField(
        required=False,
        max_length=100,
        widget=forms.TextInput(attrs={'placeholder': 'e.g. PO-1042, INV-209, Cycle Count', 'class': 'form-control'}),
    )
    notes = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={'placeholder': 'Reason or remarks...', 'rows': 2, 'class': 'form-control'}),
    )

    def clean(self):
        cleaned = super().clean()
        product = cleaned.get('product')
        movement_type = cleaned.get('movement_type')
        quantity = cleaned.get('quantity')

        if product and movement_type and quantity is not None:
            if movement_type in (StockMovement.MOVEMENT_IN, StockMovement.MOVEMENT_OUT) and quantity <= 0:
                self.add_error('quantity', 'Quantity must be greater than zero for Stock In or Stock Out.')
            if movement_type == StockMovement.MOVEMENT_OUT and quantity > product.quantity:
                self.add_error(
                    'quantity',
                    f'Cannot issue {quantity} units; only {product.quantity} currently in stock.',
                )
        return cleaned


class CategoryForm(forms.ModelForm):
    """Form for managing product categories."""

    class Meta:
        model = Category
        fields = ['name', 'description']
        widgets = {
            'name': forms.TextInput(attrs={'placeholder': 'e.g. Electronics, Office Supplies', 'class': 'form-control'}),
            'description': forms.Textarea(attrs={'placeholder': 'Category description...', 'rows': 3, 'class': 'form-control'}),
        }


class SupplierForm(forms.ModelForm):
    """Form for managing supplier contacts and details."""

    class Meta:
        model = Supplier
        fields = ['name', 'contact_name', 'email', 'phone', 'address', 'notes']
        widgets = {
            'name': forms.TextInput(attrs={'placeholder': 'Supplier company name', 'class': 'form-control'}),
            'contact_name': forms.TextInput(attrs={'placeholder': 'Primary contact person', 'class': 'form-control'}),
            'email': forms.EmailInput(attrs={'placeholder': 'orders@supplier.com', 'class': 'form-control'}),
            'phone': forms.TextInput(attrs={'placeholder': '+1 (555) 123-4567', 'class': 'form-control'}),
            'address': forms.Textarea(attrs={'placeholder': 'Street, city, country...', 'rows': 2, 'class': 'form-control'}),
            'notes': forms.Textarea(attrs={'placeholder': 'Payment terms, lead times, notes...', 'rows': 2, 'class': 'form-control'}),
        }
