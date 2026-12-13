from django.forms import (
    BaseInlineFormSet,
    inlineformset_factory,
)

from django.core.exceptions import ValidationError

from apps.inventory.forms import (
    BootstrapModelForm,
    product_label,
)
from apps.inventory.models import Product

from .models import (
    PurchaseOrder,
    PurchaseOrderLine,
)

from django import forms

class PurchaseOrderForm(BootstrapModelForm):

    class Meta:

        model = PurchaseOrder

        fields = [
            "number",
            "customer",
        ]

class ProductUnitSelect(forms.Select):

    def create_option(
        self,
        name,
        value,
        label,
        selected,
        index,
        subindex=None,
        attrs=None,
    ):

        option = super().create_option(
            name,
            value,
            label,
            selected,
            index,
            subindex=subindex,
            attrs=attrs,
        )

        product = getattr(
            value,
            "instance",
            None,
        )

        if product is not None:

            option["attrs"]["data-unit"] = (
                product.get_unit_display()
            )

        return option

class PurchaseOrderLineForm(BootstrapModelForm):

    class Meta:

        model = PurchaseOrderLine

        fields = [
            "product",
            "quantity",
        ]

        widgets = {
            "product": ProductUnitSelect(),
        }

    def __init__(self, *args, **kwargs):

        super().__init__(*args, **kwargs)

        self.fields["product"].queryset = (
            Product.objects.filter(
                is_active=True
            ).order_by("code")
        )

        self.fields["product"].label_from_instance = (
            product_label
        )

    def clean(self):

        cleaned_data = super().clean()

        product = cleaned_data.get("product")
        quantity = cleaned_data.get("quantity")

        if product and quantity is not None:

            if product.unit in {
                Product.Unit.BUCKET,
                Product.Unit.BARREL,
            }:

                if quantity != quantity.to_integral_value():

                    self.add_error(
                        "quantity",
                        "Las cubetas y barriles deben "
                        "solicitarse en cantidades enteras.",
                    )

        return cleaned_data


class BasePurchaseOrderLineFormSet(BaseInlineFormSet):

    def clean(self):

        super().clean()

        if any(self.errors):
            return

        products = set()

        for form in self.forms:

            data = form.cleaned_data

            if not data or data.get("DELETE"):
                continue

            product = data.get("product")

            if product is None:
                continue

            if product.pk in products:

                raise ValidationError(
                    "No puedes repetir el mismo producto "
                    "en diferentes líneas."
                )

            products.add(product.pk)


PurchaseOrderLineFormSet = inlineformset_factory(

    PurchaseOrder,

    PurchaseOrderLine,

    form=PurchaseOrderLineForm,

    formset=BasePurchaseOrderLineFormSet,

    extra=1,

    min_num=1,

    validate_min=True,

    max_num=20,

    validate_max=True,

    can_delete=True,

)
