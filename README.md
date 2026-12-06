# StockFlow — Django Inventory Management System

StockFlow is a full-featured web application built with **Django** and **Bootstrap 5** for managing product catalogs, stock levels, supplier relationships, categories, audit-trailed stock movements, valuation reports, and CSV/JSON exports.

---

## Key Features

- **Command-Center Dashboard (`/`)**
  - Real-time KPI cards for active SKUs, total stock units, retail valuation, estimated gross profit, and low/out-of-stock alert counts.
  - One-click stock health filters (`In Stock`, `Low Stock`, `Out of Stock`).
  - Reorder alerts panel with direct **Restock** links.
  - Category valuation breakdown and recent stock movement activity feed.

- **Product Catalog & Lifecycle (`/list/`, `/products/<id>/`)**
  - Search across product name, SKU, supplier, storage location, and description.
  - Filter by category, supplier, and stock status (`Active Only`, `In Stock`, `Low Stock`, `Out of Stock`, `Archived`, or `All`).
  - Sort by name, SKU, quantity, price, total stock value, or last updated timestamp, with pagination (15 items per page).
  - Product detail view with pricing/margin breakdown, reorder threshold, inline quick stock adjustment, archive/restore toggle, and per-SKU movement history.

- **Atomic Stock Movement Ledger (`/movements/`, `/movements/new/`)**
  - Immutable `StockMovement` audit trail recording **Stock In (`IN`)**, **Stock Out (`OUT`)**, and **Inventory Adjustment (`ADJUST`)** events.
  - Row-level locking (`transaction.atomic()` + `select_for_update()`) prevents negative stock and race conditions.
  - Automatic movement logging on initial product creation and direct quantity edits.
  - Searchable and filterable ledger with `before → after` quantities, references (e.g. PO/SO numbers), and notes.

- **Categories & Suppliers (`/categories/`, `/suppliers/`)**
  - Manage product categories with active SKU and unit aggregates.
  - Maintain a supplier directory (contact person, email, phone, address, notes) with supplier detail pages showing supplied SKUs and stock value.
  - Automatically links `Product.supplier` text entries to normalized `Supplier` records.

- **Reports, CSV Exports & JSON API**
  - **Reports (`/reports/`)**: Cost vs. retail valuation, potential gross profit, reorder recommendations with suggested order quantities and estimated restock budget, plus category and supplier breakdowns.
  - **CSV Exports**: Download filtered product catalogs (`/export/products.csv`) and stock movement logs (`/export/movements.csv`) with formula-injection neutralization.
  - **JSON API**: Read-only endpoints at `/api/summary/`, `/api/products/`, and `/api/products/<id>/`.

---

## Tech Stack

- **Backend**: Python, Django (`invproject` generated with Django 6.1.3)
- **Database**: SQLite (`invproject/db.sqlite3`)
- **Frontend**: Django Templates, Bootstrap 5.3.3, Bootstrap Icons 1.11.3
- **Forms**: Django ModelForms & `django-crispy-forms` (`crispy-bootstrap5`)

---

## Project Structure

```text
django inventory/
├── README.md
└── invproject/
    ├── manage.py
    ├── invproject/
    │   ├── settings.py
    │   └── urls.py
    └── invapp/
        ├── admin.py              # Admin configuration for all models
        ├── forms.py              # Product, StockMovement, Category, Supplier forms
        ├── models.py             # Category, Supplier, Product, StockMovement
        ├── services.py           # Atomic stock updates, KPI aggregations, CSV export
        ├── tests.py              # Unit & integration test suite
        ├── urls.py               # App routes (web UI, CSV exports, JSON API)
        ├── views.py              # Views & JSON endpoints
        ├── management/
        │   └── commands/
        │       └── seed_inventory.py
        ├── migrations/
        │   ├── 0001_initial.py
        │   └── 0002_inventory_expansion.py
        └── templates/invApp/
            ├── layout.html
            ├── home.html
            ├── product_list.html
            ├── product_detail.html
            ├── product_form.html
            ├── product_confirm_delete.html
            ├── movement_list.html
            ├── stock_adjustment_form.html
            ├── category_list.html
            ├── category_form.html
            ├── category_confirm_delete.html
            ├── supplier_list.html
            ├── supplier_detail.html
            ├── supplier_form.html
            ├── supplier_confirm_delete.html
            └── reports.html
```

---

## Getting Started

1. **Navigate to the Django project directory**

   ```bash
   cd invproject
   ```

2. **Install dependencies** (ensure Django and Crispy Forms Bootstrap 5 are installed in your active environment)

   ```bash
   pip install django crispy-bootstrap5
   ```

3. **Apply database migrations**

   ```bash
   python manage.py migrate
   ```

4. **Seed sample inventory data (optional)**

   ```bash
   python manage.py seed_inventory
   ```

   This creates sample categories, suppliers, 5 products (covering in-stock, low-stock, and out-of-stock states), and sample stock movements.

5. **Create an admin superuser (optional, for `/admin/`)**

   ```bash
   python manage.py createsuperuser
   ```

6. **Run the development server**

   ```bash
   python manage.py runserver
   ```

   Open `http://127.0.0.1:8000/` in your browser.

---

## URL Reference

| Feature | URL Path | Name |
| --- | --- | --- |
| Dashboard | `/` | `home` |
| Product Catalog | `/list/` | `product_list` |
| Add Product | `/create/` | `product_create` |
| Product Detail | `/products/<product_id>/` | `product_detail` |
| Update Product | `/update/<product_id>/` | `product_update` |
| Delete Product | `/delete/<product_id>/` | `product_delete` |
| Archive / Restore Product | `/products/<product_id>/toggle-active/` | `product_toggle_active` |
| Adjust Product Stock | `/products/<product_id>/adjust/` | `product_stock_adjust` |
| Stock Movement Ledger | `/movements/` | `movement_list` |
| Record Stock Movement | `/movements/new/` | `movement_create` |
| Categories | `/categories/` | `category_list` |
| Suppliers | `/suppliers/` | `supplier_list` |
| Valuation & Reorder Reports | `/reports/` | `reports` |
| Export Products CSV | `/export/products.csv` | `export_products_csv` |
| Export Movements CSV | `/export/movements.csv` | `export_movements_csv` |
| API Summary | `/api/summary/` | `api_summary` |
| API Product List | `/api/products/` | `api_product_list` |
| API Product Detail | `/api/products/<product_id>/` | `api_product_detail` |
| Django Admin | `/admin/` | `admin:index` |

---

## Running Tests

From inside `invproject/`:

```bash
python manage.py test
```

The test suite in `invapp/tests.py` covers product creation/listing, search and status filtering, valuation properties, archive toggles, atomic stock movement validation, negative-stock prevention, category/supplier/report views, CSV formula-injection escaping, and JSON API responses.
