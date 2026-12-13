import uuid
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone

from .models import Product, Warehouse, Pallet
from .models import StockBalance, StockMovement
from .services import register_movement

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.urls import reverse

from apps.accounts.roles import (
    OPERATOR,
    MANAGEMENT,
)

from apps.accounts.roles import SUPERVISOR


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

class MovementCaptureTests(TestCase):

    def setUp(self):

        self.user = get_user_model().objects.create_user(
            username="capture_operator",
            password="test_password",
        )

        group = Group.objects.create(
            name=OPERATOR
        )

        self.user.groups.add(group)

        self.product = Product.objects.create(
            code="FRESCA-TEST",
            name="Fresa fresca",
            cut=Product.Cut.FRESH,
            sugar=Product.Sugar.NATURAL,
            presentation=Product.Presentation.BULK,
            unit=Product.Unit.KG,
        )

        self.warehouse = Warehouse.objects.create(
            code="WH-TEST",
            name="Almacén de prueba",
            warehouse_type=Warehouse.WarehouseType.FRESH,
        )

        self.url = reverse(
            "inventory:movement_create"
        )

        self.client.force_login(self.user)

    def receipt_data(self):

        return {
            "movement_type": (
                StockMovement.MovementType.RECEIPT
            ),
            "new_pallet_code": "T-TEST-001",
            "product": self.product.pk,
            "quantity": "100.000",
            "destination_warehouse": self.warehouse.pk,
            "movement_at": timezone.localtime().strftime(
                "%Y-%m-%dT%H:%M"
            ),
            "reference": "PRUEBA-WEB",
            "idempotency_key": str(uuid.uuid4()),
        }

    def test_operator_can_open_capture(self):

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)

    def test_receipt_creates_pallet_and_movement(self):

        response = self.client.post(
            self.url,
            self.receipt_data(),
        )

        self.assertRedirects(response, self.url)

        pallet = Pallet.objects.get(
            code="T-TEST-001"
        )

        balance = StockBalance.objects.get(
            pallet=pallet,
            warehouse=self.warehouse,
        )

        self.assertEqual(
            balance.quantity,
            Decimal("100.000"),
        )

        self.assertEqual(
            StockMovement.objects.count(),
            1,
        )

    def test_duplicate_post_does_not_increase_stock(self):

        data = self.receipt_data()

        first = self.client.post(self.url, data)

        second = self.client.post(self.url, data)

        self.assertRedirects(first, self.url)

        self.assertRedirects(second, self.url)

        self.assertEqual(
            StockMovement.objects.count(),
            1,
        )

        self.assertEqual(
            Pallet.objects.count(),
            1,
        )

        balance = StockBalance.objects.get()

        self.assertEqual(
            balance.quantity,
            Decimal("100.000"),
        )

    def test_invalid_receipt_does_not_create_pallet(self):

        data = self.receipt_data()

        data["quantity"] = "-100"

        response = self.client.post(self.url, data)

        self.assertEqual(response.status_code, 200)

        self.assertTrue(
            response.context["form"].errors
        )

        self.assertEqual(
            Pallet.objects.count(),
            0,
        )

        self.assertEqual(
            StockMovement.objects.count(),
            0,
        )

    def test_operator_cannot_register_adjustment(self):

        data = self.receipt_data()

        data["movement_type"] = (
            StockMovement.MovementType.ADJUSTMENT_IN
        )

        data["reason"] = "Prueba sin autorización"

        response = self.client.post(self.url, data)

        self.assertEqual(response.status_code, 200)

        self.assertIn(
            "movement_type",
            response.context["form"].errors,
        )

        self.assertEqual(
            StockMovement.objects.count(),
            0,
        )

    def test_management_cannot_capture(self):

        user = get_user_model().objects.create_user(
            username="capture_management",
            password="test_password",
        )

        group = Group.objects.create(
            name=MANAGEMENT
        )

        user.groups.add(group)

        self.client.force_login(user)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 403)

        response = self.client.post(
            self.url,
            self.receipt_data(),
        )

        self.assertEqual(response.status_code, 403)

        self.assertEqual(
            StockMovement.objects.count(),
            0,
        )

class CatalogTests(TestCase):

    def setUp(self):

        self.user = get_user_model().objects.create_user(
            username="catalog_supervisor",
            password="test_password",
        )

        group = Group.objects.create(
            name=SUPERVISOR
        )

        self.user.groups.add(group)

        self.client.force_login(self.user)

    def test_supervisor_can_create_product(self):

        response = self.client.post(
            reverse("inventory:product_create"),
            {
                "code": "CAT-TEST",
                "name": "Producto de catálogo",
                "cut": Product.Cut.FRESH,
                "size": "",
                "sugar": Product.Sugar.NATURAL,
                "presentation": Product.Presentation.BULK,
                "unit": Product.Unit.KG,
                "is_active": "on",
            },
        )

        self.assertRedirects(
            response,
            reverse("inventory:product_list"),
        )

        self.assertTrue(
            Product.objects.filter(
                code="CAT-TEST"
            ).exists()
        )

    def test_operator_cannot_access_catalogs(self):

        user = get_user_model().objects.create_user(
            username="catalog_operator",
            password="test_password",
        )

        group = Group.objects.create(
            name=OPERATOR
        )

        user.groups.add(group)

        self.client.force_login(user)

        response = self.client.get(
            reverse("inventory:product_list")
        )

        self.assertEqual(response.status_code, 403)
