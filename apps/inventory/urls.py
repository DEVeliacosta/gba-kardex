from django.urls import path

from . import views


app_name = "inventory"


urlpatterns = [

    path(
        "movements/create/",
        views.movement_create,
        name="movement_create",
    ),

    path(
        "products/",
        views.product_list,
        name="product_list",
    ),

    path(
        "products/create/",
        views.product_form,
        name="product_create",
    ),

    path(
        "products/<int:pk>/edit/",
        views.product_form,
        name="product_edit",
    ),

    path(
        "warehouses/",
        views.warehouse_list,
        name="warehouse_list",
    ),

    path(
        "warehouses/create/",
        views.warehouse_form,
        name="warehouse_create",
    ),

    path(
        "warehouses/<int:pk>/edit/",
        views.warehouse_form,
        name="warehouse_edit",
    ),

    path(
        "pallets/",
        views.pallet_list,
        name="pallet_list",
    ),

    path(
        "kardex/",
        views.kardex,
        name="kardex",
    ),

    path(
        "stock/",
        views.stock_report,
        name="stock_report",
    ),

    path(
        "stock/export/",
        views.stock_export,
        name="stock_export",
    ),
]
