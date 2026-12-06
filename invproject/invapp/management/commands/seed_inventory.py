from django.core.management.base import BaseCommand
from django.db import transaction

from invapp.models import Category, Product, StockMovement, Supplier
from invapp.services import apply_stock_movement


class Command(BaseCommand):
    help = 'Populate sample categories, suppliers, products, and stock movements.'

    @transaction.atomic
    def handle(self, *args, **options):
        categories_data = [
            ('Electronics', 'Hardware, peripherals, lighting, and accessories'),
            ('Office Furniture', 'Desks, chairs, monitor arms, and ergonomic gear'),
            ('Office Supplies', 'Stationery, paper products, and desk organizers'),
            ('Networking', 'Routers, switches, Ethernet cables, and access points'),
        ]
        categories = {}
        for name, desc in categories_data:
            cat, _ = Category.objects.get_or_create(name=name, defaults={'description': desc})
            categories[name] = cat

        suppliers_data = [
            {
                'name': 'Light Co.',
                'contact_name': 'Elena Rostova',
                'email': 'orders@lightco.example.com',
                'phone': '+1 (555) 234-5678',
                'address': '410 Harbor Blvd, Seattle, WA',
            },
            {
                'name': 'ErgoWorks Supply',
                'contact_name': 'Marcus Vance',
                'email': 'sales@ergoworks.example.com',
                'phone': '+1 (555) 876-5432',
                'address': '890 Industrial Pkwy, Austin, TX',
            },
            {
                'name': 'NetCore Distribution',
                'contact_name': 'Priya Nair',
                'email': 'fulfillment@netcore.example.com',
                'phone': '+1 (555) 391-0044',
                'address': '1200 Tech Way, San Jose, CA',
            },
        ]
        suppliers = {}
        for sdata in suppliers_data:
            sup, _ = Supplier.objects.get_or_create(name=sdata['name'], defaults=sdata)
            suppliers[sup.name] = sup

        sample_products = [
            {
                'sku': 'ELEC-LAMP-01',
                'name': 'LED Architect Desk Lamp',
                'category': categories['Electronics'],
                'supplier': 'Light Co.',
                'supplier_ref': suppliers['Light Co.'],
                'price': 49.99,
                'cost_price': 26.50,
                'quantity': 42,
                'reorder_level': 15,
                'location': 'Aisle A - Bin 04',
                'description': 'Dimmable aluminum LED task lamp with USB-C port.',
            },
            {
                'sku': 'FURN-CHR-02',
                'name': 'Mesh Ergonomic Task Chair',
                'category': categories['Office Furniture'],
                'supplier': 'ErgoWorks Supply',
                'supplier_ref': suppliers['ErgoWorks Supply'],
                'price': 289.00,
                'cost_price': 165.00,
                'quantity': 6,
                'reorder_level': 10,
                'location': 'Zone B - Pallet 12',
                'description': 'Adjustable lumbar support and breathable mesh back.',
            },
            {
                'sku': 'NET-SW8-03',
                'name': '8-Port Gigabit Managed Switch',
                'category': categories['Networking'],
                'supplier': 'NetCore Distribution',
                'supplier_ref': suppliers['NetCore Distribution'],
                'price': 89.50,
                'cost_price': 52.00,
                'quantity': 0,
                'reorder_level': 8,
                'location': 'Cage C - Rack 02',
                'description': 'Fanless Layer-2 PoE+ desktop network switch.',
            },
            {
                'sku': 'SUPP-NBK-04',
                'name': 'Hardcover Grid Notebook (5-Pack)',
                'category': categories['Office Supplies'],
                'supplier': 'ErgoWorks Supply',
                'supplier_ref': suppliers['ErgoWorks Supply'],
                'price': 24.00,
                'cost_price': 11.20,
                'quantity': 85,
                'reorder_level': 20,
                'location': 'Aisle D - Shelf 01',
                'description': '120gsm archival paper A5 dotted/grid notebooks.',
            },
            {
                'sku': 'NET-CAT6-05',
                'name': 'Cat6A Shielded Patch Cable 3m',
                'category': categories['Networking'],
                'supplier': 'NetCore Distribution',
                'supplier_ref': suppliers['NetCore Distribution'],
                'price': 12.99,
                'cost_price': 4.80,
                'quantity': 9,
                'reorder_level': 25,
                'location': 'Aisle C - Drawer 07',
                'description': '10Gbps certified snagless Ethernet patch cord.',
            },
        ]

        created_count = 0
        for pdata in sample_products:
            product, created = Product.objects.get_or_create(sku=pdata['sku'], defaults=pdata)
            if created:
                created_count += 1
                if product.quantity > 0:
                    StockMovement.objects.create(
                        product=product,
                        movement_type=StockMovement.MOVEMENT_IN,
                        quantity_change=product.quantity,
                        previous_quantity=0,
                        new_quantity=product.quantity,
                        unit_price=product.cost_price,
                        reference='SEED-INIT',
                        notes='Initial seeded stock.',
                    )

        if created_count > 0:
            lamp = Product.objects.get(sku='ELEC-LAMP-01')
            apply_stock_movement(
                product=lamp,
                movement_type=StockMovement.MOVEMENT_OUT,
                quantity=4,
                reference='SO-1008',
                notes='Sample outbound sales order fulfillment.',
            )

        self.stdout.write(
            self.style.SUCCESS(
                f'Inventory seed complete ({created_count} new products created).'
            )
        )
