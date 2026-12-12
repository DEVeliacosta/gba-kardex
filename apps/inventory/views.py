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
