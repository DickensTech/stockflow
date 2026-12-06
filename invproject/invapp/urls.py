from django.urls import path

from . import views

urlpatterns = [
    # Dashboard
    path('', views.home_view, name='home'),

    # Products (preserving all original route paths & names)
    path('list/', views.product_list_view, name='product_list'),
    path('create/', views.product_create_view, name='product_create'),
    path('update/<int:product_id>/', views.product_update_view, name='product_update'),
    path('delete/<int:product_id>/', views.product_delete_view, name='product_delete'),
    path('products/<int:product_id>/', views.product_detail_view, name='product_detail'),
    path(
        'products/<int:product_id>/toggle-active/',
        views.product_toggle_active_view,
        name='product_toggle_active',
    ),
    path(
        'products/<int:product_id>/adjust/',
        views.stock_adjustment_view,
        name='product_stock_adjust',
    ),

    # Stock Movements
    path('movements/', views.stock_movement_list_view, name='movement_list'),
    path('movements/new/', views.stock_adjustment_view, name='movement_create'),

    # Categories
    path('categories/', views.category_list_view, name='category_list'),
    path('categories/create/', views.category_create_view, name='category_create'),
    path('categories/<int:category_id>/update/', views.category_update_view, name='category_update'),
    path('categories/<int:category_id>/delete/', views.category_delete_view, name='category_delete'),

    # Suppliers
    path('suppliers/', views.supplier_list_view, name='supplier_list'),
    path('suppliers/create/', views.supplier_create_view, name='supplier_create'),
    path('suppliers/<int:supplier_id>/', views.supplier_detail_view, name='supplier_detail'),
    path('suppliers/<int:supplier_id>/update/', views.supplier_update_view, name='supplier_update'),
    path('suppliers/<int:supplier_id>/delete/', views.supplier_delete_view, name='supplier_delete'),

    # Reports & CSV Exports
    path('reports/', views.reports_view, name='reports'),
    path('export/products.csv', views.export_products_csv_view, name='export_products_csv'),
    path('export/movements.csv', views.export_movements_csv_view, name='export_movements_csv'),

    # JSON API
    path('api/summary/', views.api_summary_view, name='api_summary'),
    path('api/products/', views.api_product_list_view, name='api_product_list'),
    path('api/products/<int:product_id>/', views.api_product_detail_view, name='api_product_detail'),
]
