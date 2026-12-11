from django.db import models


class ProductionProcess(models.Model):

    reference = models.CharField(
        "Referencia de producción",
        max_length=30,
        unique=True,
    )

    started_at = models.DateTimeField(
        "Inicio de producción",
    )

    finished_at = models.DateTimeField(
        "Término de producción",
        null=True,
        blank=True,
    )

    created_at = models.DateTimeField(
        "Fecha de captura",
        auto_now_add=True,
    )

    class Meta:
        verbose_name = "Proceso de producción"
        verbose_name_plural = "Procesos de producción"
        ordering = ["-started_at"]

        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(finished_at__isnull=True)
                    | models.Q(
                        finished_at__gte=models.F("started_at")
                    )
                ),
                name="valid_production_dates",
            ),
        ]

    #Decorador para utilizar un metodo como un campo "como un campo computado"
    @property
    def is_finished(self):
        return self.finished_at is not None

    @property
    def duration(self):
        if self.finished_at is None:
            return None

        return self.finished_at - self.started_at

    def __str__(self):
        return self.reference
