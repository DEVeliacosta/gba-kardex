import uuid

from django.conf import settings
from django.db import models


class Product(models.Model):

    class Cut(models.TextChoices):
        FRESH = "fresh", "Fresca"
        CUBE = "cube", "Cubo"
        SLICE = "slice", "Rebanada"
        WHOLE = "whole", "Entera"
        PUREE = "puree", "Puré"
        DESTEMMED = "destemmed", "Despatada"

    class Sugar(models.TextChoices):
        NATURAL = "natural", "Natural"
        SUGAR_4_1 = "4_1", "Azúcar 4+1"

    class Presentation(models.TextChoices):
        BUCKET_30 = "bucket_30", "Cubeta 30 lbs"
        BUCKET_28 = "bucket_28", "Cubeta 28 lbs"
        BARREL_400 = "barrel_400", "Barril 400 lbs"
        BULK = "bulk", "Granel"

    class Unit(models.TextChoices):
        KG = "kg", "Kilogramos"
        BUCKET = "bucket", "Cubetas"
        BARREL = "barrel", "Barriles"

    code = models.CharField("Clave",max_length=30,unique=True,)

    name = models.CharField("Descripción",max_length=150,)

    cut = models.CharField("Corte",max_length=20,choices=Cut.choices,)

    size = models.CharField("Medida",max_length=30,blank=True,default="",)

    sugar = models.CharField("Azúcar",max_length=20,choices=Sugar.choices,default=Sugar.NATURAL,)

    presentation = models.CharField("Presentación",max_length=20,choices=Presentation.choices,)

    unit = models.CharField("Unidad de inventario",max_length=10,choices=Unit.choices,)

    is_active = models.BooleanField("Activo",default=True,)

    created_at = models.DateTimeField("Fecha de creación",auto_now_add=True,)

    class Meta:
        verbose_name = "Producto"
        verbose_name_plural = "Productos"
        ordering = ["code"]

    def __str__(self):
        return f"[{self.code}] {self.name}"


class Warehouse(models.Model):

    class WarehouseType(models.TextChoices):
        FRESH = "fresh", "Fresa fresca"
        SEMI_FINISHED = "semi_finished", "Semi PT"
        INTERNAL_FROZEN = "internal_frozen", "Congelado interno"
        EXTERNAL_FROZEN = "external_frozen", "Congelado externo"

    code = models.CharField(
        "Clave",
        max_length=20,
        unique=True,
    )

    name = models.CharField(
        "Nombre",
        max_length=100,
    )

    warehouse_type = models.CharField(
        "Tipo de almacén",
        max_length=20,
        choices=WarehouseType.choices,
        unique=True,
    )

    is_active = models.BooleanField(
        "Activo",
        default=True,
    )

    class Meta:
        verbose_name = "Almacén"
        verbose_name_plural = "Almacenes"
        ordering = ["code"]

    def __str__(self):
        return self.name

class Pallet(models.Model):

    code = models.CharField(
        "Código de tarima",
        max_length=30,
        unique=True,
    )

    product = models.ForeignKey(
        Product,
        on_delete=models.PROTECT,
        related_name="pallets",
        verbose_name="Producto",
    )

    created_at = models.DateTimeField(
        "Fecha de creación",
        auto_now_add=True,
    )

    class Meta:
        verbose_name = "Tarima"
        verbose_name_plural = "Tarimas"
        ordering = ["code"]

    def __str__(self):
        return f"{self.code} - {self.product.code}"


class StockBalance(models.Model):

    pallet = models.ForeignKey(
        Pallet,
        on_delete=models.PROTECT,
        related_name="stock_balances",
        verbose_name="Tarima",
    )

    warehouse = models.ForeignKey(
        Warehouse,
        on_delete=models.PROTECT,
        related_name="stock_balances",
        verbose_name="Almacén",
    )

    quantity = models.DecimalField(
        "Existencia",
        max_digits=12,
        decimal_places=3,
        default=0,
    )

    updated_at = models.DateTimeField(
        "Última actualización",
        auto_now=True,
    )

    class Meta:
        verbose_name = "Existencia"
        verbose_name_plural = "Existencias"

        constraints = [
            models.UniqueConstraint(
                fields=["pallet", "warehouse"],
                name="unique_pallet_warehouse_balance",
            ),
            models.CheckConstraint(
                condition=models.Q(quantity__gte=0),
                name="stock_balance_non_negative",
            ),
        ]

    def __str__(self):
        return (
            f"{self.pallet.code} - "
            f"{self.warehouse.name}: {self.quantity}"
        )

class StockMovement(models.Model):

    class MovementType(models.TextChoices):
        RECEIPT = "receipt", "Entrada por recepción"
        PRODUCTION_OUT = "production_out", "Salida a producción"
        PRODUCTION_IN = "production_in", "Entrada de producción"
        IQF_IN = "iqf_in", "Entrada maquila IQF"
        TRANSFER = "transfer", "Traspaso"
        SHIPMENT = "shipment", "Salida por embarque"
        DETECTOR = "detector", "Paso por detector"
        ADJUSTMENT_IN = "adjustment_in", "Ajuste positivo"
        ADJUSTMENT_OUT = "adjustment_out", "Ajuste negativo"

    movement_type = models.CharField(
        "Tipo de movimiento",
        max_length=30,
        choices=MovementType.choices,
    )

    pallet = models.ForeignKey(
        Pallet,
        on_delete=models.PROTECT,
        related_name="movements",
        verbose_name="Tarima",
    )

    quantity = models.DecimalField(
        "Cantidad",
        max_digits=12,
        decimal_places=3,
    )

    source_warehouse = models.ForeignKey(
        Warehouse,
        on_delete=models.PROTECT,
        related_name="outgoing_movements",
        verbose_name="Almacén de origen",
        null=True,
        blank=True,
    )

    destination_warehouse = models.ForeignKey(
        Warehouse,
        on_delete=models.PROTECT,
        related_name="incoming_movements",
        verbose_name="Almacén de destino",
        null=True,
        blank=True,
    )

    production_process = models.ForeignKey(
        "production.ProductionProcess",
        on_delete=models.PROTECT,
        related_name="movements",
        verbose_name="Proceso de producción",
        null=True,
        blank=True,
    )

    purchase_order = models.ForeignKey(
        "orders.PurchaseOrder",
        on_delete=models.PROTECT,
        related_name="movements",
        verbose_name="Orden de cliente",
        null=True,
        blank=True,
    )

    reference = models.CharField(
        "Referencia",
        max_length=100,
        blank=True,
        default="",
    )

    reason = models.TextField(
        "Motivo del ajuste",
        blank=True,
        default="",
    )

    movement_at = models.DateTimeField(
        "Fecha y hora del movimiento",
        null=True,
        blank=True,
    )

    created_at = models.DateTimeField(
        "Fecha y hora de captura",
        auto_now_add=True,
    )

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="stock_movements",
        verbose_name="Usuario",
    )

    idempotency_key = models.UUIDField(
        "Identificador de operación",
        default=uuid.uuid4,
        unique=True,
        editable=False,
    )

    class Meta:
        verbose_name = "Movimiento de inventario"
        verbose_name_plural = "Movimientos de inventario"
        ordering = ["-created_at", "-id"]

        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantity__gt=0),
                name="stock_movement_positive_quantity",
            ),
        ]

        indexes = [
            models.Index(
                fields=["pallet", "movement_at"],
                name="movement_pallet_date_idx",
            ),
            models.Index(
                fields=["movement_type", "movement_at"],
                name="movement_type_date_idx",
            ),
        ]

    def __str__(self):
        return (
            f"{self.pallet.code} - "
            f"{self.get_movement_type_display()}"
        )
