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

from django.db.models import Q


MovementType = StockMovement.MovementType

def product_label(product):
    return f"{product.name} [{product.code}]"


def pallet_label(pallet):
    return (
        f"{pallet.code} - "
        f"{product_label(pallet.product)}"
    )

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
                pallet_label
        )

        self.fields["product"].queryset = (
            Product.objects.filter(is_active=True)
            .order_by("code")
        )

        self.fields["product"].label_from_instance = (
            product_label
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

        order_filter = Q(
            status=PurchaseOrder.Status.OPEN
        )

        if self.is_bound:

            raw_key = self.data.get(
                self.add_prefix("idempotency_key")
            )

            try:

                key = uuid.UUID(str(raw_key))

            except (ValueError, TypeError):

                key = None

            if key is not None:

                existing_order_id = (
                    StockMovement.objects.filter(
                        idempotency_key=key,
                        created_by=user,
                        movement_type=MovementType.SHIPMENT,
                    )
                    .values_list(
                        "purchase_order_id",
                        flat=True,
                    )
                    .first()
                )

                if existing_order_id is not None:

                    order_filter |= Q(
                        pk=existing_order_id,
                        status=PurchaseOrder.Status.FULFILLED,
                    )

        self.fields["purchase_order"].queryset = (
            PurchaseOrder.objects.filter(
                order_filter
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

    def clean(self):

        cleaned_data = super().clean()

        movement_type = cleaned_data.get(
            "movement_type"
        )

        if not movement_type:
            return cleaned_data

        pallet = cleaned_data.get("pallet")

        new_pallet_code = cleaned_data.get(
            "new_pallet_code"
        )

        product = cleaned_data.get("product")

        incoming_types = {
            MovementType.RECEIPT,
            MovementType.PRODUCTION_IN,
            MovementType.IQF_IN,
            MovementType.ADJUSTMENT_IN,
        }

        outgoing_types = {
            MovementType.PRODUCTION_OUT,
            MovementType.SHIPMENT,
            MovementType.ADJUSTMENT_OUT,
        }

        production_types = {
            MovementType.PRODUCTION_IN,
            MovementType.PRODUCTION_OUT,
        }

        adjustment_types = {
            MovementType.ADJUSTMENT_IN,
            MovementType.ADJUSTMENT_OUT,
        }

        if pallet and (new_pallet_code or product):

            self.add_error(
                "pallet",
                "Selecciona una tarima existente o crea una nueva.",
            )

        elif not pallet:

            if movement_type not in incoming_types:

                self.add_error(
                    "pallet",
                    "Debes seleccionar una tarima existente.",
                )

            else:

                if not new_pallet_code:

                    self.add_error(
                        "new_pallet_code",
                        "Ingresa el código de la nueva tarima.",
                    )

                if not product:

                    self.add_error(
                        "product",
                        "Selecciona el producto.",
                    )

        if movement_type in incoming_types:

            cleaned_data["source_warehouse"] = None

            if not cleaned_data.get(
                "destination_warehouse"
            ):

                self.add_error(
                    "destination_warehouse",
                    "Selecciona el almacén de destino.",
                )

        elif movement_type in outgoing_types:

            cleaned_data["destination_warehouse"] = None

            if not cleaned_data.get(
                "source_warehouse"
            ):

                self.add_error(
                    "source_warehouse",
                    "Selecciona el almacén de origen.",
                )

        elif movement_type == MovementType.TRANSFER:

            if not cleaned_data.get(
                "source_warehouse"
            ):

                self.add_error(
                    "source_warehouse",
                    "Selecciona el almacén de origen.",
                )

            if not cleaned_data.get(
                "destination_warehouse"
            ):

                self.add_error(
                    "destination_warehouse",
                    "Selecciona el almacén de destino.",
                )

        elif movement_type == MovementType.DETECTOR:

            source = cleaned_data.get(
                "source_warehouse"
            )

            if not source:

                self.add_error(
                    "source_warehouse",
                    "Selecciona el almacén de inspección.",
                )

            cleaned_data["destination_warehouse"] = (
                source
            )

        if movement_type == MovementType.IQF_IN:

            cleaned_data["movement_at"] = None

        elif not cleaned_data.get("movement_at"):

            self.add_error(
                "movement_at",
                "Ingresa la fecha y hora operativa.",
            )

        if movement_type == MovementType.SHIPMENT:

            if not cleaned_data.get(
                "purchase_order"
            ):

                self.add_error(
                    "purchase_order",
                    "Selecciona una orden del cliente.",
                )

        else:

            cleaned_data["purchase_order"] = None

        if movement_type in production_types:

            if not cleaned_data.get(
                "production_reference"
            ):

                self.add_error(
                    "production_reference",
                    "Ingresa la referencia de producción.",
                )

        else:

            cleaned_data["production_reference"] = ""

        if movement_type in adjustment_types:

            if not cleaned_data.get("reason"):

                self.add_error(
                    "reason",
                    "Ingresa el motivo del ajuste.",
                )

        else:

            cleaned_data["reason"] = ""

        return cleaned_data

class BootstrapModelForm(forms.ModelForm):

    def __init__(self, *args, **kwargs):

        super().__init__(*args, **kwargs)

        for field in self.fields.values():

            if isinstance(field.widget, forms.CheckboxInput):

                field.widget.attrs["class"] = (
                    "form-check-input"
                )

            elif isinstance(field.widget, forms.Select):

                field.widget.attrs["class"] = (
                    "form-select"
                )

            else:

                field.widget.attrs["class"] = (
                    "form-control"
                )


class ProductForm(BootstrapModelForm):

    class Meta:

        model = Product

        fields = [
            "code",
            "name",
            "cut",
            "size",
            "sugar",
            "presentation",
            "unit",
            "is_active",
        ]


class WarehouseForm(BootstrapModelForm):

    class Meta:

        model = Warehouse

        fields = [
            "code",
            "name",
            "warehouse_type",
            "is_active",
        ]

class KardexFilterForm(forms.Form):

    product = forms.ModelChoiceField(
        label="Producto",
        queryset=Product.objects.none(),
        required=False,
        empty_label="Todos los productos",
    )

    pallet = forms.ModelChoiceField(
        label="Tarima",
        queryset=Pallet.objects.none(),
        required=False,
        empty_label="Todas las tarimas",
    )

    def __init__(self, *args, **kwargs):

        super().__init__(*args, **kwargs)

        self.fields["product"].queryset = (
            Product.objects.order_by("code")
        )

        self.fields["pallet"].queryset = (
            Pallet.objects.select_related("product")
            .order_by("code")
        )

        self.fields["product"].label_from_instance = (
            product_label
        )

        self.fields["pallet"].label_from_instance = (
            pallet_label
        )

        for field in self.fields.values():

            field.widget.attrs["class"] = "form-select"

    def clean(self):

        cleaned_data = super().clean()

        product = cleaned_data.get("product")

        pallet = cleaned_data.get("pallet")

        if not product and not pallet:

            raise forms.ValidationError(
                "Selecciona un producto o una tarima."
            )

        if product and pallet:

            if pallet.product_id != product.pk:

                self.add_error(
                    "pallet",
                    "La tarima no pertenece al producto seleccionado.",
                )

        return cleaned_data

class StockReportFilterForm(forms.Form):

    warehouse = forms.ModelChoiceField(
        label="Almacén",
        queryset=Warehouse.objects.none(),
        required=False,
        empty_label="Todos los almacenes",
    )

    product = forms.ModelChoiceField(
        label="Producto",
        queryset=Product.objects.none(),
        required=False,
        empty_label="Todos los productos",
    )

    show_zero = forms.BooleanField(
        label="Incluir existencias en cero",
        required=False,
    )

    def __init__(self, *args, **kwargs):

        super().__init__(*args, **kwargs)

        self.fields["warehouse"].queryset = (
            Warehouse.objects.order_by("name")
        )

        self.fields["product"].queryset = (
            Product.objects.order_by("code")
        )

        self.fields["product"].label_from_instance = (
            product_label
        )

        self.fields["warehouse"].widget.attrs[
            "class"
        ] = "form-select"

        self.fields["product"].widget.attrs[
            "class"
        ] = "form-select"

        self.fields["show_zero"].widget.attrs[
            "class"
        ] = "form-check-input"

