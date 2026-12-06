from django.test import TestCase
from django.urls import reverse

from .models import Category, Product, StockMovement, Supplier
from .services import apply_stock_movement, csv_safe


class ProductCreateViewTests(TestCase):
    def test_saves_valid_product(self):
        response = self.client.post(
            reverse('product_create'),
            {
                'name': 'Desk lamp',
                'sku': 'LAMP-001',
                'price': '24.99',
                'quantity': '5',
                'supplier': 'Light Co.',
            },
        )

        self.assertRedirects(response, reverse('product_list'))
        self.assertTrue(
            Product.objects.filter(
                name='Desk lamp',
                sku='LAMP-001',
                price=24.99,
                quantity=5,
                supplier='Light Co.',
            ).exists()
        )
        product = Product.objects.get(sku='LAMP-001')
        self.assertEqual(product.movements.count(), 1)
        self.assertEqual(product.movements.first().movement_type, StockMovement.MOVEMENT_IN)

    def test_product_form_renders_a_post_form_with_csrf(self):
        response = self.client.get(reverse('product_create'))

        self.assertContains(response, '<form method="post"', html=False)
        self.assertContains(response, 'name="csrfmiddlewaretoken"', html=False)
        self.assertContains(response, 'btn-success btn-block', html=False)


class ProductListViewTests(TestCase):
    def test_action_links_use_the_product_primary_key(self):
        product = Product.objects.create(
            name='Desk lamp',
            sku='LAMP-002',
            price=24.99,
            quantity=5,
            supplier='Light Co.',
        )

        response = self.client.get(reverse('product_list'))

        self.assertContains(
            response,
            reverse('product_update', args=[product.product_id]),
        )
        self.assertContains(
            response,
            reverse('product_delete', args=[product.product_id]),
        )

    def test_search_and_status_filters(self):
        cat = Category.objects.create(name='Lighting')
        Product.objects.create(
            name='Studio Lamp',
            sku='LMP-100',
            category=cat,
            price=40.0,
            quantity=0,
            reorder_level=5,
            supplier='Light Co.',
        )
        Product.objects.create(
            name='Office Chair',
            sku='CHR-200',
            price=150.0,
            quantity=25,
            reorder_level=5,
            supplier='Ergo Co.',
        )

        resp_search = self.client.get(reverse('product_list'), {'q': 'LMP-100'})
        self.assertContains(resp_search, 'Studio Lamp')
        self.assertNotContains(resp_search, 'Office Chair')

        resp_oos = self.client.get(reverse('product_list'), {'status': 'out_of_stock'})
        self.assertContains(resp_oos, 'Studio Lamp')
        self.assertNotContains(resp_oos, 'Office Chair')


class ProductModelAndLifecycleTests(TestCase):
    def test_stock_status_and_valuation_properties(self):
        product = Product.objects.create(
            name='Monitor Stand',
            sku='MON-01',
            price=50.0,
            cost_price=30.0,
            quantity=4,
            reorder_level=5,
            supplier='Desk Depot',
        )
        self.assertEqual(product.stock_value, 200.0)
        self.assertEqual(product.cost_value, 120.0)
        self.assertEqual(product.unit_margin, 20.0)
        self.assertEqual(product.profit_margin_pct, 40.0)
        self.assertEqual(product.stock_status, 'low_stock')
        self.assertIsNotNone(product.supplier_ref)

    def test_detail_404_for_missing_product(self):
        response = self.client.get(reverse('product_detail', args=[99999]))
        self.assertEqual(response.status_code, 404)

    def test_archive_and_restore_toggle(self):
        product = Product.objects.create(
            name='USB Hub',
            sku='USB-09',
            price=19.99,
            quantity=12,
            supplier='Tech Supply',
        )
        response = self.client.post(reverse('product_toggle_active', args=[product.product_id]))
        self.assertRedirects(response, reverse('product_detail', args=[product.product_id]))
        product.refresh_from_db()
        self.assertFalse(product.is_active)
        self.assertEqual(product.stock_status, 'inactive')


class StockMovementTests(TestCase):
    def setUp(self):
        self.product = Product.objects.create(
            name='Wireless Mouse',
            sku='MSE-01',
            price=29.99,
            cost_price=15.0,
            quantity=10,
            reorder_level=5,
            supplier='Peripherals Inc.',
        )

    def test_apply_stock_movements_and_prevent_negative(self):
        m_in = apply_stock_movement(self.product, StockMovement.MOVEMENT_IN, 5, reference='PO-1')
        self.assertEqual(m_in.new_quantity, 15)

        m_out = apply_stock_movement(self.product, StockMovement.MOVEMENT_OUT, 8, reference='SO-1')
        self.assertEqual(m_out.new_quantity, 7)

        m_adj = apply_stock_movement(self.product, StockMovement.MOVEMENT_ADJUST, 12, reference='COUNT')
        self.assertEqual(m_adj.quantity_change, 5)
        self.assertEqual(m_adj.new_quantity, 12)

        with self.assertRaises(ValueError):
            apply_stock_movement(self.product, StockMovement.MOVEMENT_OUT, 50)

    def test_stock_adjustment_view(self):
        response = self.client.post(
            reverse('product_stock_adjust', args=[self.product.product_id]),
            {
                'product': self.product.product_id,
                'movement_type': StockMovement.MOVEMENT_IN,
                'quantity': '15',
                'reference': 'PO-777',
                'notes': 'Restock batch',
            },
        )
        self.assertRedirects(response, reverse('product_detail', args=[self.product.product_id]))
        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity, 25)


class CategorySupplierReportsAndApiTests(TestCase):
    def setUp(self):
        self.cat = Category.objects.create(name='Cables', description='All cables')
        self.sup = Supplier.objects.create(name='Cable Corp', email='hello@cable.example.com')
        self.product = Product.objects.create(
            name='HDMI Cable',
            sku='HDMI-01',
            category=self.cat,
            price=15.0,
            cost_price=5.0,
            quantity=3,
            reorder_level=5,
            supplier='Cable Corp',
            supplier_ref=self.sup,
        )

    def test_dashboard_and_reports_render(self):
        home_resp = self.client.get(reverse('home'))
        self.assertEqual(home_resp.status_code, 200)
        self.assertContains(home_resp, 'HDMI Cable')

        reports_resp = self.client.get(reverse('reports'))
        self.assertEqual(reports_resp.status_code, 200)
        self.assertContains(reports_resp, 'Reorder Recommendations')

    def test_csv_export_and_formula_sanitization(self):
        self.assertEqual(csv_safe('=SUM(A1:A2)'), "'=SUM(A1:A2)")
        self.assertEqual(csv_safe('Normal SKU'), 'Normal SKU')

        resp = self.client.get(reverse('export_products_csv'))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp['Content-Type'], 'text/csv')
        self.assertIn('HDMI-01', resp.content.decode('utf-8'))

    def test_json_api_endpoints(self):
        summary_resp = self.client.get(reverse('api_summary'))
        self.assertEqual(summary_resp.status_code, 200)
        self.assertEqual(summary_resp.json()['total_products'], 1)

        list_resp = self.client.get(reverse('api_product_list'))
        self.assertEqual(list_resp.status_code, 200)
        self.assertEqual(list_resp.json()['count'], 1)

        detail_resp = self.client.get(reverse('api_product_detail', args=[self.product.product_id]))
        self.assertEqual(detail_resp.status_code, 200)
        self.assertEqual(detail_resp.json()['sku'], 'HDMI-01')
