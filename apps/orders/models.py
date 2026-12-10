from django.db import models


class PurchaseOrder(models.Model):

    class Status(models.TextChoices):
        OPEN = "open", "Abierta"
        FULFILLED = "fulfilled", "Surtida"
        CANCELLED = "cancelled", "Cancelada"

    number = models.CharField(
        "Número de orden",
        max_length=30,
        unique=True,
    )

    customer = models.CharField(
        "Cliente",
        max_length=150,
    )

    status = models.CharField(
        "Estado",
        max_length=15,
        choices=Status.choices,
        default=Status.OPEN,
    )

    created_at = models.DateTimeField(
        "Fecha de creación",
        auto_now_add=True,
    )

    class Meta:
        verbose_name = "Orden de cliente"
        verbose_name_plural = "Ordenes de clientes"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.number} - {self.customer}"


class PurchaseOrderLine(models.Model):

    order = models.ForeignKey(
        PurchaseOrder,
        on_delete=models.PROTECT,
        related_name="lines",
        verbose_name="Orden",
    )

    product = models.ForeignKey(
        "inventory.Product",
        on_delete=models.PROTECT,
        related_name="order_lines",
        verbose_name="Producto",
    )

    quantity = models.DecimalField(
        "Cantidad solicitada",
        max_digits=12,
        decimal_places=3,
    )

    class Meta:
        verbose_name = "Línea de orden"
        verbose_name_plural = "Líneas de órdenes"

        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantity__gt=0),
                name="order_line_positive_quantity",
            ),
            models.UniqueConstraint(
                fields=["order", "product"],
                name="unique_product_per_order",
            ),
        ]

    def __str__(self):
        return f"{self.order.number} - {self.product.code}"
