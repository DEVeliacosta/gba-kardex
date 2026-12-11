import uuid

from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.inventory.models import (
    Product,
    Warehouse,
    Pallet,
    StockBalance,
    StockMovement,
)
from apps.inventory.services import register_movement

from apps.orders.models import (
    PurchaseOrder,
    PurchaseOrderLine,
)


MovementType = StockMovement.MovementType


def local_datetime(value):
    return datetime.fromisoformat(value).replace(
        tzinfo=ZoneInfo("America/Mexico_City")
    )


class Command(BaseCommand):

    help = "Carga los datos de demostración de GBA Alimentos."

    @transaction.atomic
    def handle(self, *args, **options):
        #Orquestador lconlofigcade
        call_command("setup_demo_users")

        user = get_user_model().objects.get(
            username="operador"
        )

        products = self._create_products()
        warehouses = self._create_warehouses()
        pallets = self._create_pallets(products)
        orders = self._create_orders(products)

        self._create_movements(
            user,
            pallets,
            warehouses,
            orders,
        )

        self._show_balances(pallets)

        self.stdout.write(
            self.style.SUCCESS(
                "Datos de demostración cargados correctamente."
            )
        )

    def _create_products(self):

        data = [
            (
                "FRESCA",
                "Fresa fresca",
                Product.Cut.FRESH,
                "",
                Product.Sugar.NATURAL,
                Product.Presentation.BULK,
                Product.Unit.KG,
            ),
            (
                "FC12N",
                "Fresa cubo 1/2 natural",
                Product.Cut.CUBE,
                "1/2",
                Product.Sugar.NATURAL,
                Product.Presentation.BUCKET_30,
                Product.Unit.BUCKET,
            ),
            (
                "FC38A",
                "Fresa cubo 3/8 con azúcar 4+1",
                Product.Cut.CUBE,
                "3/8",
                Product.Sugar.SUGAR_4_1,
                Product.Presentation.BUCKET_28,
                Product.Unit.BUCKET,
            ),
            (
                "FREN",
                "Fresa entera natural",
                Product.Cut.WHOLE,
                "",
                Product.Sugar.NATURAL,
                Product.Presentation.BUCKET_30,
                Product.Unit.BUCKET,
            ),
            (
                "FPUR",
                "Puré de fresa natural",
                Product.Cut.PUREE,
                "",
                Product.Sugar.NATURAL,
                Product.Presentation.BARREL_400,
                Product.Unit.BARREL,
            ),
            (
                "FDES",
                "Fresa despatada (semi PT)",
                Product.Cut.DESTEMMED,
                "",
                Product.Sugar.NATURAL,
                Product.Presentation.BULK,
                Product.Unit.KG,
            ),
        ]

        products = {}

        for (
            code,
            name,
            cut,
            size,
            sugar,
            presentation,
            unit,
        ) in data:

            product, _ = Product.objects.get_or_create(
                code=code,
                defaults={
                    "name": name,
                    "cut": cut,
                    "size": size,
                    "sugar": sugar,
                    "presentation": presentation,
                    "unit": unit,
                },
            )

            products[code] = product

        self.stdout.write(
            self.style.SUCCESS(
                f"{len(products)} productos disponibles."
            )
        )

        return products

    def _create_warehouses(self):

        data = [
            (
                "WH-FRESH",
                "Fresa fresca",
                Warehouse.WarehouseType.FRESH,
            ),
            (
                "WH-SEMI",
                "Semi PT",
                Warehouse.WarehouseType.SEMI_FINISHED,
            ),
            (
                "WH-INT",
                "Congelado interno",
                Warehouse.WarehouseType.INTERNAL_FROZEN,
            ),
            (
                "WH-EXT",
                "Congelado externo",
                Warehouse.WarehouseType.EXTERNAL_FROZEN,
            ),
        ]

        warehouses = {}

        for code, name, warehouse_type in data:

            warehouse, _ = Warehouse.objects.get_or_create(
                code=code,
                defaults={
                    "name": name,
                    "warehouse_type": warehouse_type,
                },
            )

            warehouses[code] = warehouse

        self.stdout.write(
            self.style.SUCCESS(
                f"{len(warehouses)} almacenes disponibles."
            )
        )

        return warehouses

    def _create_pallets(self, products):

        data = [
            ("T-001", "FRESCA"),
            ("T-090", "FREN"),
            ("T-101", "FDES"),
            ("T-102", "FC12N"),
        ]

        pallets = {}

        for code, product_code in data:

            pallet, _ = Pallet.objects.get_or_create(
                code=code,
                defaults={
                    "product": products[product_code],
                },
            )

            if pallet.product_id != products[product_code].pk:
                raise CommandError(
                    f"La tarima {code} tiene otro producto asignado."
                )

            pallets[code] = pallet

        self.stdout.write(
            self.style.SUCCESS(
                f"{len(pallets)} tarimas disponibles."
            )
        )

        return pallets

    def _create_orders(self, products):

        data = [
            ("PO-310", "Cliente demo A", "FC12N", "30"),
            ("PO-305", "Cliente demo B", "FREN", "20"),
        ]

        orders = {}

        for number, customer, product_code, quantity in data:

            order, _ = PurchaseOrder.objects.get_or_create(
                number=number,
                defaults={
                    "customer": customer,
                },
            )

            PurchaseOrderLine.objects.get_or_create(
                order=order,
                product=products[product_code],
                defaults={
                    "quantity": Decimal(quantity),
                },
            )

            orders[number] = order

        self.stdout.write(
            self.style.SUCCESS(
                f"{len(orders)} órdenes disponibles."
            )
        )

        return orders

    def _movement_key(self, number):

        return uuid.uuid5(
            uuid.NAMESPACE_URL,
            f"gba-kardex/demo/movement/{number}",
        )

    def _create_movements(
        self,
        user,
        pallets,
        warehouses,
        orders,
    ):

        movements = [
            # 1. Recepción de fresa fresca
            {
                "movement_type": MovementType.RECEIPT,
                "pallet": pallets["T-001"],
                "quantity": 1200,
                "destination_warehouse": warehouses["WH-FRESH"],
                "movement_at": local_datetime("2026-12-01 07:30"),
                "reference": "NR-1450",
            },

            # 2. Salida a producción
            {
                "movement_type": MovementType.PRODUCTION_OUT,
                "pallet": pallets["T-001"],
                "quantity": 1200,
                "source_warehouse": warehouses["WH-FRESH"],
                "movement_at": local_datetime("2026-12-01 08:15"),
                "production_reference": "PROD-001",
            },

            # 3. Entrada de maquila IQF
            {
                "movement_type": MovementType.IQF_IN,
                "pallet": pallets["T-090"],
                "quantity": 40,
                "destination_warehouse": warehouses["WH-INT"],
                "movement_at": None,
                "reference": "MAQ-22",
            },

            # 4. Entrada de producto semiterminado
            {
                "movement_type": MovementType.PRODUCTION_IN,
                "pallet": pallets["T-101"],
                "quantity": 350,
                "destination_warehouse": warehouses["WH-SEMI"],
                "movement_at": local_datetime("2026-12-01 11:40"),
                "production_reference": "PROD-001",
            },

            # 5. Entrada de producto terminado
            {
                "movement_type": MovementType.PRODUCTION_IN,
                "pallet": pallets["T-102"],
                "quantity": 24,
                "destination_warehouse": warehouses["WH-INT"],
                "movement_at": local_datetime("2026-12-01 11:40"),
                "production_reference": "PROD-001",
            },

            # 6. Paso por detector
            {
                "movement_type": MovementType.DETECTOR,
                "pallet": pallets["T-102"],
                "quantity": 10,
                "source_warehouse": warehouses["WH-INT"],
                "destination_warehouse": warehouses["WH-INT"],
                "movement_at": local_datetime("2026-12-01 13:00"),
            },

            # 7. Retorno de Semi PT a producción
            {
                "movement_type": MovementType.PRODUCTION_OUT,
                "pallet": pallets["T-101"],
                "quantity": 350,
                "source_warehouse": warehouses["WH-SEMI"],
                "movement_at": local_datetime("2026-12-02 09:00"),
                "production_reference": "PROD-002",
            },

            # 8. Traspaso a congelado externo
            {
                "movement_type": MovementType.TRANSFER,
                "pallet": pallets["T-102"],
                "quantity": 24,
                "source_warehouse": warehouses["WH-INT"],
                "destination_warehouse": warehouses["WH-EXT"],
                "movement_at": local_datetime("2026-12-02 10:30"),
            },

            # 9. Embarque inválido por existencia insuficiente
            {
                "movement_type": MovementType.SHIPMENT,
                "pallet": pallets["T-102"],
                "quantity": 30,
                "source_warehouse": warehouses["WH-EXT"],
                "purchase_order": orders["PO-310"],
                "movement_at": local_datetime("2026-12-03 08:00"),
            },

            # 10. Embarque válido
            {
                "movement_type": MovementType.SHIPMENT,
                "pallet": pallets["T-090"],
                "quantity": 20,
                "source_warehouse": warehouses["WH-INT"],
                "purchase_order": orders["PO-305"],
                "movement_at": local_datetime("2026-12-03 08:05"),
            },
        ]

        accepted = 0
        rejected = 0

        for number, data in enumerate(movements, start=1):

            # No repetir un embarque deliberadamente inválido
            # si los datos de demostración ya fueron cargados.
            if number == 9 and StockMovement.objects.filter(
                idempotency_key=self._movement_key(10)
            ).exists():

                self.stdout.write(
                    "Movimiento 9: omitido en recarga de datos."
                )

                continue

            try:
                movement = register_movement(
                    user=user,
                    idempotency_key=self._movement_key(number),
                    **data,
                )

            except ValidationError as error:

                if number != 9 or not any(
                    "Existencia insuficiente" in message
                    for message in error.messages
                ):
                    raise CommandError(
                        f"Error inesperado en movimiento {number}: "
                        f"{error.messages}"
                    ) from error

                rejected += 1

                self.stdout.write(
                    self.style.WARNING(
                        f"Movimiento {number} rechazado: "
                        f"{' '.join(error.messages)}"
                    )
                )

            else:

                if number == 9:
                    raise CommandError(
                        "El embarque inválido no debió aceptarse."
                    )

                accepted += 1

                self.stdout.write(
                    self.style.SUCCESS(
                        f"Movimiento {number} válido: {movement}"
                    )
                )

        self.stdout.write(
            f"Movimientos válidos procesados: {accepted}"
        )

        self.stdout.write(
            f"Movimientos rechazados: {rejected}"
        )

    def _show_balances(self, pallets):

        self.stdout.write("\nEXISTENCIAS FINALES")

        balances = (
            StockBalance.objects.filter(
                pallet__in=pallets.values()
            )
            .select_related(
                "pallet__product",
                "warehouse",
            )
            .order_by("pallet__code", "warehouse__code")
        )

        for balance in balances:

            self.stdout.write(
                f"{balance.pallet.code} | "
                f"{balance.pallet.product.code} | "
                f"{balance.warehouse.name} | "
                f"{balance.quantity} "
                f"{balance.pallet.product.get_unit_display()}"
            )
