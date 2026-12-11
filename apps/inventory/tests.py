import uuid
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone

from .models import Product, Warehouse, Pallet
from .models import StockBalance, StockMovement
from .services import register_movement


class StockMovementTests(TestCase):

    def setUp(self):
        self.user = get_user_model().objects.create_superuser(
            username="test_admin",
            password="test_password",
        )

        self.product = Product.objects.create(
            code="FC12N",
            name="Fresa cubo natural",
            cut=Product.Cut.CUBE,
            size="1/2",
            presentation=Product.Presentation.BUCKET_30,
            unit=Product.Unit.BUCKET,
        )

        self.internal = Warehouse.objects.create(
            code="WH-INT",
            name="Congelado interno",
            warehouse_type=(
                Warehouse.WarehouseType.INTERNAL_FROZEN
            ),
        )

        self.external = Warehouse.objects.create(
            code="WH-EXT",
            name="Congelado externo",
            warehouse_type=(
                Warehouse.WarehouseType.EXTERNAL_FROZEN
            ),
        )

        self.pallet = Pallet.objects.create(
            code="T-102",
            product=self.product,
        )

        self.register(
            StockMovement.MovementType.RECEIPT,
            24,
            destination_warehouse=self.internal,
        )

    def register(self, movement_type, quantity, **kwargs):
        kwargs.setdefault("idempotency_key", uuid.uuid4())
        kwargs.setdefault("movement_at", timezone.now())

        return register_movement(
            movement_type=movement_type,
            pallet=self.pallet,
            quantity=quantity,
            user=self.user,
            **kwargs,
        )

    def get_quantity(self, warehouse):
        return StockBalance.objects.get(
            pallet=self.pallet,
            warehouse=warehouse,
        ).quantity

    def test_receipt(self):
        self.assertEqual(
            self.get_quantity(self.internal),
            Decimal("24"),
        )

    def test_negative_stock_is_rejected(self):
        with self.assertRaises(ValidationError):
            self.register(
                StockMovement.MovementType.ADJUSTMENT_OUT,
                30,
                source_warehouse=self.internal,
                reason="Prueba de existencia insuficiente",
            )

        self.assertEqual(
            self.get_quantity(self.internal),
            Decimal("24"),
        )

        self.assertEqual(StockMovement.objects.count(), 1)

    def test_detector_does_not_consume_stock(self):
        self.register(
            StockMovement.MovementType.DETECTOR,
            10,
            source_warehouse=self.internal,
            destination_warehouse=self.internal,
        )

        self.assertEqual(
            self.get_quantity(self.internal),
            Decimal("24"),
        )

        self.assertEqual(StockMovement.objects.count(), 2)

    def test_transfer(self):
        self.register(
            StockMovement.MovementType.TRANSFER,
            24,
            source_warehouse=self.internal,
            destination_warehouse=self.external,
        )

        self.assertEqual(
            self.get_quantity(self.internal),
            Decimal("0"),
        )

        self.assertEqual(
            self.get_quantity(self.external),
            Decimal("24"),
        )

    def test_duplicate_movement(self):
        key = uuid.uuid4()
        movement_at = timezone.now()

        params = {
            "destination_warehouse": self.internal,
            "idempotency_key": key,
            "movement_at": movement_at,
        }

        first = self.register(
            StockMovement.MovementType.RECEIPT,
            10,
            **params,
        )

        second = self.register(
            StockMovement.MovementType.RECEIPT,
            10,
            **params,
        )

        self.assertEqual(first.pk, second.pk)

        self.assertEqual(
            self.get_quantity(self.internal),
            Decimal("34"),
        )

        self.assertEqual(StockMovement.objects.count(), 2)
