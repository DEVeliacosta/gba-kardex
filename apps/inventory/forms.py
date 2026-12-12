import uuid

from decimal import Decimal

from django import forms
from django.utils import timezone

from apps.accounts.roles import SUPERVISOR, has_role

from apps.inventory.models import (
    Product,
    Warehouse,
    Pallet,
    StockMovement,
)

from apps.orders.models import PurchaseOrder


MovementType = StockMovement.MovementType

class MovementForm(forms.Form):

    movement_type = forms.ChoiceField(
        label="Tipo de movimiento",
        choices=MovementType.choices,
    )

    pallet = forms.ModelChoiceField(
        label="Tarima existente",
        queryset=Pallet.objects.none(),
        required=False,
    )

    new_pallet_code = forms.CharField(
        label="Código de nueva tarima",
        max_length=30,
        required=False,
    )

    product = forms.ModelChoiceField(
        label="Producto de nueva tarima",
        queryset=Product.objects.none(),
        required=False,
    )

    quantity = forms.DecimalField(
        label="Cantidad",
        max_digits=12,
        decimal_places=3,
        min_value=Decimal("0.001"),
    )

    source_warehouse = forms.ModelChoiceField(
        label="Almacén de origen",
        queryset=Warehouse.objects.none(),
        required=False,
    )

    destination_warehouse = forms.ModelChoiceField(
        label="Almacén de destino",
        queryset=Warehouse.objects.none(),
        required=False,
    )

    purchase_order = forms.ModelChoiceField(
        label="Orden del cliente",
        queryset=PurchaseOrder.objects.none(),
        required=False,
    )

    production_reference = forms.CharField(
        label="Referencia de producción",
        max_length=30,
        required=False,
    )

    movement_at = forms.DateTimeField(
        label="Fecha y hora operativa",
        required=False,
        widget=forms.DateTimeInput(
            format="%Y-%m-%dT%H:%M",
            attrs={"type": "datetime-local"},
        ),
    )

    reference = forms.CharField(
        label="Referencia",
        max_length=100,
        required=False,
    )

    reason = forms.CharField(
        label="Motivo del ajuste",
        required=False,
        widget=forms.Textarea(
            attrs={"rows": 3}
        ),
    )

    idempotency_key = forms.UUIDField(
        widget=forms.HiddenInput(),
    )

    def __init__(self, *args, user, **kwargs):

        super().__init__(*args, **kwargs)

        self.user = user

        self.fields["pallet"].queryset = (
            Pallet.objects.select_related("product")
            .order_by("code")
        )

        self.fields["pallet"].label_from_instance = (
            lambda pallet:
                f"{pallet.code} - {pallet.product.code}"
        )

        self.fields["product"].queryset = (
            Product.objects.filter(is_active=True)
            .order_by("code")
        )

        warehouses = Warehouse.objects.filter(
            is_active=True
        ).order_by("name")

        self.fields["source_warehouse"].queryset = (
            warehouses
        )

        self.fields["destination_warehouse"].queryset = (
            warehouses
        )

        self.fields["purchase_order"].queryset = (
            PurchaseOrder.objects.exclude(
                status=PurchaseOrder.Status.CANCELLED
            ).order_by("number")
        )

        if not has_role(user, SUPERVISOR):

            self.fields["movement_type"].choices = [
                (value, label)
                for value, label in MovementType.choices
                if value not in {
                    MovementType.ADJUSTMENT_IN,
                    MovementType.ADJUSTMENT_OUT,
                }
            ]

        if not self.is_bound:

            self.initial.setdefault(
                "idempotency_key",
                uuid.uuid4(),
            )

            self.initial.setdefault(
                "movement_at",
                timezone.localtime().replace(
                    second=0,
                    microsecond=0,
                ),
            )

        for field in self.fields.values():

            if isinstance(
                field.widget,
                forms.HiddenInput,
            ):
                continue

            if isinstance(field.widget, forms.Select):

                field.widget.attrs["class"] = (
                    "form-select"
                )

            else:

                field.widget.attrs["class"] = (
                    "form-control"
                )

        self.fields["quantity"].widget.attrs.update({
            "step": "0.001",
            "inputmode": "decimal",
        })
    