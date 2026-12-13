from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import (
    PermissionDenied,
    ValidationError,
)
from django.db import transaction
from django.shortcuts import render, redirect

from apps.accounts.roles import (
    OPERATOR,
    SUPERVISOR,
    has_role,
)

from .forms import MovementForm
from .models import Pallet
from .services import register_movement

from django.shortcuts import get_object_or_404

from .forms import ProductForm, WarehouseForm
from .models import Product, Warehouse, StockMovement

from decimal import Decimal

from apps.accounts.roles import MANAGEMENT

from .forms import KardexFilterForm
from .reports import get_kardex_rows

from django.http import (
    HttpResponse,
    HttpResponseBadRequest,
)

from .forms import StockReportFilterForm

from .reports import get_stock_rows

from .exports import build_stock_workbook

@login_required
def movement_create(request):

    if not has_role(
        request.user,
        OPERATOR,
        SUPERVISOR,
    ):

        raise PermissionDenied(
            "No tienes permiso para capturar movimientos."
        )

    if request.method == "POST":

        form = MovementForm(
            request.POST,
            user=request.user,
        )

        if form.is_valid():

            try:

                with transaction.atomic():

                    data = form.cleaned_data

                    pallet = data.get("pallet")

                    if pallet is None:

                        pallet, created = (
                            Pallet.objects.get_or_create(
                                code=data["new_pallet_code"],
                                defaults={
                                    "product": data["product"],
                                },
                            )
                        )

                        if pallet.product_id != data["product"].pk:

                            raise ValidationError(
                                "La tarima ya pertenece a otro producto."
                            )

                    movement = register_movement(
                        movement_type=data["movement_type"],
                        pallet=pallet,
                        quantity=data["quantity"],
                        user=request.user,
                        idempotency_key=data["idempotency_key"],
                        source_warehouse=data.get(
                            "source_warehouse"
                        ),
                        destination_warehouse=data.get(
                            "destination_warehouse"
                        ),
                        purchase_order=data.get(
                            "purchase_order"
                        ),
                        production_reference=data.get(
                            "production_reference", ""
                        ),
                        movement_at=data.get(
                            "movement_at"
                        ),
                        reference=data.get(
                            "reference", ""
                        ),
                        reason=data.get(
                            "reason", ""
                        ),
                    )

            except ValidationError as error:

                for message in error.messages:

                    form.add_error(
                        None,
                        message,
                    )

            else:

                messages.success(
                    request,
                    f"Movimiento registrado correctamente: {movement}",
                )

                return redirect(
                    "inventory:movement_create"
                )

    else:

        form = MovementForm(
            user=request.user
        )

    return render(
        request,
        "inventory/movement_form.html",
        {
            "form": form,
        },
    )

def _require_supervisor(user):

    if not has_role(user, SUPERVISOR):

        raise PermissionDenied(
            "Solo un supervisor puede administrar catálogos."
        )

@login_required
def product_list(request):

    _require_supervisor(request.user)

    products = Product.objects.order_by("code")

    rows = [
        {
            "cells": [
                product.code,
                product.name,
                product.get_cut_display(),
                product.size,
                product.get_presentation_display(),
                product.get_unit_display(),
                "Activo" if product.is_active else "Inactivo",
            ],
            "pk": product.pk,
        }
        for product in products
    ]

    return render(
        request,
        "inventory/catalog_list.html",
        {
            "title": "Productos",
            "headers": [
                "Código",
                "Nombre",
                "Corte",
                "Medida",
                "Presentación",
                "Unidad",
                "Estado",
            ],
            "rows": rows,
            "create_url": "inventory:product_create",
            "edit_url": "inventory:product_edit",
        },
    )

@login_required
def product_form(request, pk=None):

    _require_supervisor(request.user)

    product = None

    if pk is not None:

        product = get_object_or_404(
            Product,
            pk=pk,
        )

    if request.method == "POST":

        form = ProductForm(
            request.POST,
            instance=product,
        )

        if form.is_valid():

            if product is not None:

                # Conservar la definición de productos
                # que ya tienen movimientos registrados.

                protected_fields = {
                    "code",
                    "cut",
                    "size",
                    "sugar",
                    "presentation",
                    "unit",
                }

                has_movements = (
                    StockMovement.objects.filter(
                        pallet__product_id=pk
                    ).exists()
                )

                if (
                    has_movements
                    and protected_fields.intersection(
                        form.changed_data
                    )
                ):

                    form.add_error(
                        None,
                        "No puedes modificar las características "
                        "de un producto con movimientos registrados.",
                    )

            if not form.errors:

                form.save()

                messages.success(
                    request,
                    "Producto guardado correctamente.",
                )

                return redirect(
                    "inventory:product_list"
                )

    else:

        form = ProductForm(instance=product)

    return render(
        request,
        "inventory/catalog_form.html",
        {
            "form": form,
            "title": (
                "Editar producto"
                if product is not None
                else "Nuevo producto"
            ),
            "back_url": "inventory:product_list",
        },
    )

@login_required
def warehouse_list(request):

    _require_supervisor(request.user)

    warehouses = Warehouse.objects.order_by("code")

    rows = [
        {
            "cells": [
                warehouse.code,
                warehouse.name,
                warehouse.get_warehouse_type_display(),
                "Activo" if warehouse.is_active else "Inactivo",
            ],
            "pk": warehouse.pk,
        }
        for warehouse in warehouses
    ]

    return render(
        request,
        "inventory/catalog_list.html",
        {
            "title": "Almacenes",
            "headers": [
                "Código",
                "Nombre",
                "Tipo",
                "Estado",
            ],
            "rows": rows,
            "create_url": "inventory:warehouse_create",
            "edit_url": "inventory:warehouse_edit",
        },
    )

@login_required
def warehouse_form(request, pk=None):

    _require_supervisor(request.user)

    warehouse = None

    if pk is not None:

        warehouse = get_object_or_404(
            Warehouse,
            pk=pk,
        )

    if request.method == "POST":

        form = WarehouseForm(
            request.POST,
            instance=warehouse,
        )

        if form.is_valid():

            if warehouse is not None:

                protected_fields = {
                    "code",
                    "warehouse_type",
                }

                has_movements = (
                    warehouse.incoming_movements.exists()
                    or warehouse.outgoing_movements.exists()
                )

                if (
                    has_movements
                    and protected_fields.intersection(
                        form.changed_data
                    )
                ):

                    form.add_error(
                        None,
                        "No puedes modificar el código o tipo "
                        "de un almacén con movimientos registrados.",
                    )

                if (
                    not form.cleaned_data["is_active"]
                    and warehouse.stock_balances.filter(
                        quantity__gt=0
                    ).exists()
                ):

                    form.add_error(
                        "is_active",
                        "No puedes desactivar un almacén con existencias.",
                    )

            if not form.errors:

                form.save()

                messages.success(
                    request,
                    "Almacén guardado correctamente.",
                )

                return redirect(
                    "inventory:warehouse_list"
                )

    else:

        form = WarehouseForm(instance=warehouse)

    return render(
        request,
        "inventory/catalog_form.html",
        {
            "form": form,
            "title": (
                "Editar almacén"
                if warehouse is not None
                else "Nuevo almacén"
            ),
            "back_url": "inventory:warehouse_list",
        },
    )

@login_required
def pallet_list(request):

    _require_supervisor(request.user)

    pallets = (
        Pallet.objects.select_related("product")
        .order_by("code")
    )

    rows = [
        {
            "cells": [
                pallet.code,
                pallet.product.code,
                pallet.product.name,
                pallet.product.get_unit_display(),
            ],
            "pk": pallet.pk,
        }
        for pallet in pallets
    ]

    return render(
        request,
        "inventory/catalog_list.html",
        {
            "title": "Tarimas",
            "headers": [
                "Código",
                "Producto",
                "Descripción",
                "Unidad",
            ],
            "rows": rows,
        },
    )

@login_required
def kardex(request):

    if not has_role(
        request.user,
        SUPERVISOR,
        MANAGEMENT,
    ):

        raise PermissionDenied(
            "No tienes permiso para consultar el Kardex."
        )

    form = KardexFilterForm(
        request.GET or None
    )

    rows = []

    total = Decimal("0")

    searched = False

    scope_label = ""

    unit_label = ""

    if form.is_bound and form.is_valid():

        product = form.cleaned_data.get("product")

        pallet = form.cleaned_data.get("pallet")

        rows = get_kardex_rows(
            product=product,
            pallet=pallet,
        )

        searched = True

        if pallet is not None:

            scope_label = pallet.code

            unit_label = (
                pallet.product.get_unit_display()
            )

        else:

            scope_label = product.code

            unit_label = product.get_unit_display()

        if rows:

            total = rows[-1]["balance"]

    return render(
        request,
        "inventory/kardex.html",
        {
            "form": form,
            "rows": rows,
            "total": total,
            "searched": searched,
            "scope_label": scope_label,
            "unit_label": unit_label,
        },
    )

@login_required
def stock_report(request):

    if not has_role(
        request.user,
        SUPERVISOR,
        MANAGEMENT,
    ):

        raise PermissionDenied(
            "No tienes permiso para consultar existencias."
        )

    form = StockReportFilterForm(
        request.GET
    )

    rows = []

    if form.is_valid():

        rows = get_stock_rows(
            **form.cleaned_data
        )

    return render(
        request,
        "inventory/stock_report.html",
        {
            "form": form,
            "rows": rows,
        },
    )

@login_required
def stock_export(request):

    if not has_role(
        request.user,
        SUPERVISOR,
        MANAGEMENT,
    ):

        raise PermissionDenied(
            "No tienes permiso para exportar existencias."
        )

    form = StockReportFilterForm(
        request.GET
    )

    if not form.is_valid():

        return HttpResponseBadRequest(
            "Los filtros de exportación no son válidos."
        )

    rows = get_stock_rows(
        **form.cleaned_data
    )

    content = build_stock_workbook(rows)

    response = HttpResponse(
        content,
        content_type=(
            "application/vnd.openxmlformats-"
            "officedocument.spreadsheetml.sheet"
        ),
    )

    response["Content-Disposition"] = (
        'attachment; filename="existencias.xlsx"'
    )

    return response
