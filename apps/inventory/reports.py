from decimal import Decimal

from .models import StockMovement
from django.db.models import F, Sum

from .models import Product, StockBalance

def get_movement_delta(movement):

    has_source = movement.source_warehouse_id is not None

    has_destination = (
        movement.destination_warehouse_id is not None
    )

    if has_destination and not has_source:
        return movement.quantity

    if has_source and not has_destination:
        return -movement.quantity

    return Decimal("0")


def get_kardex_rows(*, product=None, pallet=None):

    if product is None and pallet is None:

        raise ValueError(
            "Debes indicar un producto o una tarima."
        )

    movements = (
        StockMovement.objects.select_related(
            "pallet__product",
            "source_warehouse",
            "destination_warehouse",
            "created_by",
            "production_process",
            "purchase_order",
        )
        .order_by("created_at", "pk")
    )

    if product is not None:

        movements = movements.filter(
            pallet__product=product
        )

    if pallet is not None:

        movements = movements.filter(
            pallet=pallet
        )

    balance = Decimal("0")

    rows = []

    for movement in movements:

        delta = get_movement_delta(movement)

        balance += delta

        rows.append({
            "movement": movement,
            "delta": delta,
            "balance": balance,
        })

    return rows

def get_stock_rows(
    *,
    warehouse=None,
    product=None,
    show_zero=False,
):

    balances = StockBalance.objects.all()

    if warehouse is not None:

        balances = balances.filter(
            warehouse=warehouse
        )

    if product is not None:

        balances = balances.filter(
            pallet__product=product
        )

    rows = (
        balances.values(
            warehouse_code=F("warehouse__code"),
            warehouse_name=F("warehouse__name"),
            product_code=F("pallet__product__code"),
            product_name=F("pallet__product__name"),
            unit=F("pallet__product__unit"),
        )
        .annotate(
            total=Sum("quantity")
        )
        .order_by(
            "warehouse_code",
            "product_code",
        )
    )

    if not show_zero:

        rows = rows.filter(
            total__gt=0
        )

    unit_labels = dict(
        Product.Unit.choices
    )

    result = list(rows)

    for row in result:

        row["unit_label"] = unit_labels.get(
            row["unit"],
            row["unit"],
        )

    return result
