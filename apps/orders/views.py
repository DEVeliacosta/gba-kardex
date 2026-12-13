from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Sum
from django.shortcuts import (
    get_object_or_404,
    redirect,
    render,
)
from django.views.decorators.http import require_POST

from apps.accounts.roles import (
    SUPERVISOR,
    MANAGEMENT,
    has_role,
)

from apps.inventory.models import StockMovement

from .forms import (
    PurchaseOrderForm,
    PurchaseOrderLineFormSet,
)

from .models import PurchaseOrder

@login_required
def order_list(request):

    if not has_role(
        request.user,
        SUPERVISOR,
        MANAGEMENT,
    ):

        raise PermissionDenied(
            "No tienes permiso para consultar órdenes."
        )

    status = request.GET.get("status", "")

    orders = PurchaseOrder.objects.order_by(
        "-created_at",
        "-pk",
    )

    if status in PurchaseOrder.Status.values:

        orders = orders.filter(status=status)

    else:

        status = ""

    return render(
        request,
        "orders/order_list.html",
        {
            "orders": orders,
            "selected_status": status,
            "statuses": PurchaseOrder.Status.choices,
        },
    )

@login_required
def order_create(request):

    if not has_role(request.user, SUPERVISOR):

        raise PermissionDenied(
            "Solo un supervisor puede crear órdenes."
        )

    order = PurchaseOrder()

    if request.method == "POST":

        form = PurchaseOrderForm(
            request.POST,
            instance=order,
        )

        formset = PurchaseOrderLineFormSet(
            request.POST,
            instance=order,
            prefix="lines",
        )

        form_valid = form.is_valid()
        formset_valid = formset.is_valid()

        if form_valid and formset_valid:

            with transaction.atomic():

                order = form.save()

                formset.instance = order

                formset.save()

            messages.success(
                request,
                "Orden creada correctamente.",
            )

            return redirect(
                "orders:order_detail",
                pk=order.pk,
            )

    else:

        form = PurchaseOrderForm(
            instance=order
        )

        formset = PurchaseOrderLineFormSet(
            instance=order,
            prefix="lines",
        )

    return render(
        request,
        "orders/order_form.html",
        {
            "form": form,
            "formset": formset,
        },
    )

@login_required
def order_detail(request, pk):

    if not has_role(
        request.user,
        SUPERVISOR,
        MANAGEMENT,
    ):

        raise PermissionDenied(
            "No tienes permiso para consultar órdenes."
        )

    order = get_object_or_404(
        PurchaseOrder,
        pk=pk,
    )

    shipments = StockMovement.objects.filter(
        purchase_order=order,
        movement_type=StockMovement.MovementType.SHIPMENT,
    )

    shipped_by_product = dict(

        shipments.values("pallet__product_id")
        .annotate(
            total=Sum("quantity")
        )
        .values_list(
            "pallet__product_id",
            "total",
        )

    )

    lines = []

    for line in order.lines.select_related("product"):

        shipped = shipped_by_product.get(
            line.product_id,
            Decimal("0"),
        )

        lines.append({
            "product": line.product,
            "requested": line.quantity,
            "shipped": shipped,
            "remaining": line.quantity - shipped,
        })

    return render(
        request,
        "orders/order_detail.html",
        {
            "order": order,
            "lines": lines,
            "can_cancel": (
                has_role(request.user, SUPERVISOR)
                and order.status == PurchaseOrder.Status.OPEN
            ),
        },
    )

@login_required
@require_POST
def order_cancel(request, pk):

    if not has_role(request.user, SUPERVISOR):

        raise PermissionDenied(
            "Solo un supervisor puede cancelar órdenes."
        )

    with transaction.atomic():

        order = get_object_or_404(

            PurchaseOrder.objects.select_for_update(),

            pk=pk,

        )

        if order.status != PurchaseOrder.Status.OPEN:

            messages.error(
                request,
                "Solo puedes cancelar órdenes abiertas.",
            )

        elif StockMovement.objects.filter(
            purchase_order=order,
            movement_type=StockMovement.MovementType.SHIPMENT,
        ).exists():

            messages.error(
                request,
                "No puedes cancelar una orden "
                "que ya tiene embarques registrados.",
            )

        else:

            order.status = PurchaseOrder.Status.CANCELLED

            order.save(
                update_fields=["status"]
            )

            messages.success(
                request,
                "Orden cancelada correctamente.",
            )

    return redirect(
        "orders:order_detail",
        pk=pk,
    )
