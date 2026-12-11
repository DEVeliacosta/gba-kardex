import uuid
from decimal import Decimal

from django.core.exceptions import ValidationError, PermissionDenied
from django.db import IntegrityError, transaction
from django.db.models import Sum
from django.utils import timezone

from apps.orders.models import PurchaseOrder
from apps.production.models import ProductionProcess

from .models import Pallet, Product, StockBalance, StockMovement


MovementType = StockMovement.MovementType

#Importaciones y constantes
INCOMING_TYPES = {
    MovementType.RECEIPT,
    MovementType.PRODUCTION_IN,
    MovementType.IQF_IN,
    MovementType.ADJUSTMENT_IN,
}

OUTGOING_TYPES = {
    MovementType.PRODUCTION_OUT,
    MovementType.SHIPMENT,
    MovementType.ADJUSTMENT_OUT,
}

ADJUSTMENT_TYPES = {
    MovementType.ADJUSTMENT_IN,
    MovementType.ADJUSTMENT_OUT,
}

PRODUCTION_TYPES = {
    MovementType.PRODUCTION_IN,
    MovementType.PRODUCTION_OUT,
}

#Validación de movimientos
def _validate_movement(movement):
    movement_type = movement.movement_type
    source = movement.source_warehouse
    destination = movement.destination_warehouse

    if movement_type in INCOMING_TYPES:
        if source or not destination:
            raise ValidationError(
                "La entrada requiere únicamente un almacén de destino."
            )

    elif movement_type in OUTGOING_TYPES:
        if not source or destination:
            raise ValidationError(
                "La salida requiere únicamente un almacén de origen."
            )

    elif movement_type == MovementType.TRANSFER:
        if not source or not destination:
            raise ValidationError(
                "El traspaso requiere almacén de origen y destino."
            )

        if source == destination:
            raise ValidationError(
                "Los almacenes deben ser diferentes."
            )

    elif movement_type == MovementType.DETECTOR:
        if not source or source != destination:
            raise ValidationError(
                "El detector debe registrarse en el mismo almacén."
            )

    else:
        raise ValidationError("Tipo de movimiento inválido.")

    if movement_type in ADJUSTMENT_TYPES:
        if not movement.reason.strip():
            raise ValidationError(
                "El ajuste requiere un motivo."
            )

    if movement_type == MovementType.IQF_IN:
        if movement.movement_at is not None:
            raise ValidationError(
                "La maquila IQF no debe tener hora de entrada."
            )
    else:
        if movement.movement_at is None:
            raise ValidationError(
                "Debe indicar la fecha y hora del movimiento."
            )

        if timezone.is_naive(movement.movement_at):
            raise ValidationError(
                "La fecha debe incluir una zona horaria."
            )

    product = movement.pallet.product

    if product.unit in (Product.Unit.BUCKET, Product.Unit.BARREL):
        if movement.quantity != movement.quantity.to_integral_value():
            raise ValidationError(
                "Las cubetas y barriles requieren cantidades enteras."
            )

    if movement_type == MovementType.SHIPMENT:
        if not movement.purchase_order_id:
            raise ValidationError(
                "El embarque requiere una orden de cliente."
            )
    elif movement.purchase_order_id:
        raise ValidationError(
            "Solo los embarques pueden vincularse a una orden."
        )

    if movement_type not in PRODUCTION_TYPES:
        if movement.production_process_id:
            raise ValidationError(
                "Este movimiento no corresponde a producción."
            )

#Desarrollar la lógica de existencias
#Consultar, incrementar y disminuir cantidades
def _get_balance(pallet, warehouse):
    balance, _ = StockBalance.objects.get_or_create(
        pallet=pallet,
        warehouse=warehouse,
        defaults={"quantity": Decimal("0")},
    )

    return balance


def _increase_stock(pallet, warehouse, quantity):
    balance = _get_balance(pallet, warehouse)

    balance.quantity += quantity
    balance.save(update_fields=["quantity", "updated_at"])


def _check_available_stock(pallet, warehouse, quantity):
    balance = _get_balance(pallet, warehouse)

    if balance.quantity < quantity:
        raise ValidationError(
            f"Existencia insuficiente en {warehouse.name}. "
            f"Disponible: {balance.quantity}. "
            f"Solicitado: {quantity}."
        )

    return balance


def _decrease_stock(pallet, warehouse, quantity):
    balance = _check_available_stock(
        pallet,
        warehouse,
        quantity,
    )

    balance.quantity -= quantity
    balance.save(update_fields=["quantity", "updated_at"])

#Aplicar el efecto del movimiento inv
def _apply_stock_movement(movement):
    movement_type = movement.movement_type

    if movement_type in INCOMING_TYPES:
        _increase_stock(
            movement.pallet,
            movement.destination_warehouse,
            movement.quantity,
        )

    elif movement_type in OUTGOING_TYPES:
        _decrease_stock(
            movement.pallet,
            movement.source_warehouse,
            movement.quantity,
        )

    elif movement_type == MovementType.TRANSFER:
        _decrease_stock(
            movement.pallet,
            movement.source_warehouse,
            movement.quantity,
        )

        _increase_stock(
            movement.pallet,
            movement.destination_warehouse,
            movement.quantity,
        )

    elif movement_type == MovementType.DETECTOR:
        _check_available_stock(
            movement.pallet,
            movement.source_warehouse,
            movement.quantity,
        )

#Sincronizar los procesos de producción
#Horarios de producción
def _apply_production(movement, production_reference):
    if movement.movement_type not in PRODUCTION_TYPES:
        return

    production_reference = production_reference.strip()

    if not production_reference:
        raise ValidationError(
            "Debe indicar una referencia de producción."
        )

    if len(production_reference) > 30:
        raise ValidationError(
            "La referencia de producción admite hasta 30 caracteres."
        )

    if movement.movement_type == MovementType.PRODUCTION_OUT:

        #Bloquea el registro recuperando durante la transaccion
        #Search o Create dependiendo si tiene registros o no
        process, _ = (
            ProductionProcess.objects.select_for_update()
            .get_or_create(
                reference=production_reference,
                defaults={
                    "started_at": movement.movement_at,
                },
            )
        )

        if process.is_finished:
            raise ValidationError(
                "El proceso de producción ya está terminado."
            )

        if process.started_at != movement.movement_at:
            raise ValidationError(
                "La hora de salida debe coincidir con "
                "el inicio de producción."
            )

    else:
        try:
            process = (
                ProductionProcess.objects.select_for_update()
                .get(reference=production_reference)
            )
        except ProductionProcess.DoesNotExist:
            raise ValidationError(
                "El proceso de producción no existe."
            )

        if movement.movement_at < process.started_at:
            raise ValidationError(
                "El término de producción no puede ser "
                "anterior al inicio."
            )

        if process.finished_at is None:
            process.finished_at = movement.movement_at
            process.save(update_fields=["finished_at"])

        elif process.finished_at != movement.movement_at:
            raise ValidationError(
                "La hora de entrada debe coincidir con "
                "el término de producción."
            )

    movement.production_process = process

# Validar las órdenes de clientes
# Embarques y POs
def _get_shipped_quantity(order, product):
    result = StockMovement.objects.filter(
        purchase_order=order,
        movement_type=MovementType.SHIPMENT,
        pallet__product=product,
    ).aggregate(total=Sum("quantity"))

    return result["total"] or Decimal("0")


def _validate_purchase_order(movement):
    if movement.movement_type != MovementType.SHIPMENT:
        return

    order = PurchaseOrder.objects.select_for_update().get(
        pk=movement.purchase_order_id
    )

    movement.purchase_order = order

    if order.status == PurchaseOrder.Status.CANCELLED:
        raise ValidationError(
            "No se permiten embarques de órdenes canceladas."
        )

    if order.status == PurchaseOrder.Status.FULFILLED:
        raise ValidationError(
            "La orden ya se encuentra surtida."
        )

    product = movement.pallet.product

    line = order.lines.filter(product=product).first()

    if line is None:
        raise ValidationError(
            "El producto no pertenece a la orden seleccionada."
        )

    shipped = _get_shipped_quantity(order, product)
    remaining = line.quantity - shipped

    if movement.quantity > remaining:
        raise ValidationError(
            f"La cantidad supera lo pendiente de surtir. "
            f"Pendiente: {remaining}."
        )


def _update_purchase_order_status(order):
    if order is None:
        return

    lines = list(order.lines.select_related("product"))

    if lines and all(
        _get_shipped_quantity(order, line.product) >= line.quantity
        for line in lines
    ):
        order.status = PurchaseOrder.Status.FULFILLED
        order.save(update_fields=["status"])


#Implementar permisos e idempotencia
#Validaciones de seguridad
def _validate_permissions(user, movement_type):
    if not user.is_authenticated or not user.is_active:
        raise PermissionDenied("Usuario no autorizado.")

    if user.is_superuser:
        return

    roles = set(
        user.groups.values_list("name", flat=True)
    )

    if movement_type in ADJUSTMENT_TYPES:
        if "Supervisor" not in roles:
            raise PermissionDenied(
                "Solo un supervisor puede realizar ajustes."
            )

    elif not roles.intersection({"Operador", "Supervisor"}):
        raise PermissionDenied(
            "El usuario no tiene permiso para capturar movimientos."
        )


def _get_existing_movement(movement, production_reference):
    existing = StockMovement.objects.filter(
        idempotency_key=movement.idempotency_key
    ).first()

    if existing is None:
        return None

    fields = (
        "movement_type",
        "pallet_id",
        "quantity",
        "source_warehouse_id",
        "destination_warehouse_id",
        "purchase_order_id",
        "movement_at",
        "reference",
        "reason",
        "created_by_id",
    )

    same_payload = all(
        getattr(existing, field) == getattr(movement, field)
        for field in fields
    )

    existing_production = (
        existing.production_process.reference
        if existing.production_process_id
        else ""
    )

    if (
        not same_payload
        or existing_production != production_reference
    ):
        raise ValidationError(
            "El identificador ya pertenece a otro movimiento."
        )

    return existing

def register_movement(
    *,
    movement_type,
    pallet,
    quantity,
    user,
    idempotency_key,
    source_warehouse=None,
    destination_warehouse=None,
    purchase_order=None,
    production_reference="",
    movement_at=None,
    reference="",
    reason="",
):
    #Validar usuario y permisos
    _validate_permissions(user, movement_type)

    try:
        operation_key = uuid.UUID(str(idempotency_key))
    except (ValueError, TypeError, AttributeError):
        raise ValidationError(
            "Identificador de operación inválido."
        )
    #Validar cantidad y datos
    quantity_field = StockMovement._meta.get_field("quantity")
    quantity = quantity_field.clean(quantity, None)

    if quantity <= 0:
        raise ValidationError(
            "La cantidad debe ser mayor que cero."
        )

    production_reference = production_reference.strip()

    if (
        production_reference
        and movement_type not in PRODUCTION_TYPES
    ):
        raise ValidationError(
            "La referencia de producción no aplica."
        )

    movement = StockMovement(
        movement_type=movement_type,
        pallet=pallet,
        quantity=quantity,
        source_warehouse=source_warehouse,
        destination_warehouse=destination_warehouse,
        purchase_order=purchase_order,
        movement_at=movement_at,
        created_by=user,
        reference=reference.strip(),
        reason=reason.strip(),
        idempotency_key=operation_key,
    )

    _validate_movement(movement)

    try:
        with transaction.atomic():

            movement.pallet = (
                Pallet.objects.select_for_update()
                .select_related("product")
                .get(pk=pallet.pk)
            )

            existing = _get_existing_movement(
                movement,
                production_reference,
            )

            if existing is not None:
                return existing

            _validate_movement(movement)

            _validate_purchase_order(movement)

            _apply_production(
                movement,
                production_reference,
            )

            movement.full_clean(
                exclude=["idempotency_key"]
            )

            _apply_stock_movement(movement)

            movement.save(force_insert=True)

            _update_purchase_order_status(
                movement.purchase_order
            )

            return movement

    except IntegrityError:
        existing = _get_existing_movement(
            movement,
            production_reference,
        )

        if existing is not None:
            return existing

        raise

