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
