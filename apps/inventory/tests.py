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

from io import StringIO

from django.core.management import call_command

from .reports import get_kardex_rows

from io import BytesIO

from openpyxl import load_workbook

from .reports import get_stock_rows

from apps.orders.models import PurchaseOrder

from .forms import MovementForm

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

class KardexTests(TestCase):

    @classmethod
    def setUpTestData(cls):

        call_command(
            "seed_demo",
            stdout=StringIO(),
        )

        User = get_user_model()

        cls.operator = User.objects.get(
            username="operador"
        )

        cls.supervisor = User.objects.get(
            username="supervisor"
        )

        cls.management = User.objects.get(
            username="gerencia"
        )

        cls.pallet = Pallet.objects.get(
            code="T-102"
        )

        cls.product = cls.pallet.product

        cls.url = reverse("inventory:kardex")

    def setUp(self):

        self.client.force_login(
            self.supervisor
        )

    def test_pallet_running_balance(self):

        rows = get_kardex_rows(
            pallet=self.pallet
        )

        self.assertEqual(len(rows), 3)

        self.assertEqual(
            [row["balance"] for row in rows],
            [
                Decimal("24"),
                Decimal("24"),
                Decimal("24"),
            ],
        )

        self.assertEqual(
            [row["delta"] for row in rows],
            [
                Decimal("24"),
                Decimal("0"),
                Decimal("0"),
            ],
        )

    def test_iqf_has_no_operational_datetime(self):

        pallet = Pallet.objects.get(
            code="T-090"
        )

        rows = get_kardex_rows(
            pallet=pallet
        )

        self.assertEqual(len(rows), 2)

        self.assertIsNone(
            rows[0]["movement"].movement_at
        )

        self.assertEqual(
            rows[0]["balance"],
            Decimal("40"),
        )

        self.assertEqual(
            rows[1]["balance"],
            Decimal("20"),
        )

    def test_product_kardex_combines_pallets(self):

        pallet = Pallet.objects.create(
            code="T-KARDEX-TEST",
            product=self.product,
        )

        warehouse = Warehouse.objects.get(
            code="WH-INT"
        )

        register_movement(
            movement_type=(
                StockMovement.MovementType.RECEIPT
            ),
            pallet=pallet,
            quantity=Decimal("6"),
            destination_warehouse=warehouse,
            movement_at=timezone.now(),
            user=self.operator,
            idempotency_key=uuid.uuid4(),
        )

        rows = get_kardex_rows(
            product=self.product
        )

        self.assertEqual(len(rows), 4)

        self.assertEqual(
            rows[-1]["balance"],
            Decimal("30"),
        )

    def test_incompatible_filters_are_rejected(self):

        another_pallet = Pallet.objects.get(
            code="T-090"
        )

        response = self.client.get(
            self.url,
            {
                "product": self.product.pk,
                "pallet": another_pallet.pk,
            },
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertIn(
            "pallet",
            response.context["form"].errors,
        )

        self.assertFalse(
            response.context["searched"]
        )

    def test_management_can_view_kardex(self):

        self.client.force_login(
            self.management
        )

        response = self.client.get(
            self.url,
            {
                "pallet": self.pallet.pk,
            },
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertEqual(
            response.context["total"],
            Decimal("24"),
        )

    def test_operator_cannot_view_kardex(self):

        self.client.force_login(
            self.operator
        )

        response = self.client.get(
            self.url
        )

        self.assertEqual(
            response.status_code,
            403,
        )

    def test_kardex_requires_login(self):

        self.client.logout()

        response = self.client.get(
            self.url
        )

        self.assertEqual(
            response.status_code,
            302,
        )


class StockReportTests(TestCase):

    @classmethod
    def setUpTestData(cls):

        call_command(
            "seed_demo",
            stdout=StringIO(),
        )

        User = get_user_model()

        cls.operator = User.objects.get(
            username="operador"
        )

        cls.supervisor = User.objects.get(
            username="supervisor"
        )

        cls.management = User.objects.get(
            username="gerencia"
        )

        cls.internal = Warehouse.objects.get(
            code="WH-INT"
        )

        cls.external = Warehouse.objects.get(
            code="WH-EXT"
        )

        cls.product = Product.objects.get(
            code="FC12N"
        )

        cls.url = reverse(
            "inventory:stock_report"
        )

        cls.export_url = reverse(
            "inventory:stock_export"
        )

    def setUp(self):

        self.client.force_login(
            self.supervisor
        )

    def test_report_shows_positive_stock(self):

        rows = get_stock_rows()

        result = {
            (
                row["warehouse_code"],
                row["product_code"],
            ): row["total"]
            for row in rows
        }

        self.assertEqual(
            result,
            {
                ("WH-INT", "FREN"): Decimal("20"),
                ("WH-EXT", "FC12N"): Decimal("24"),
            },
        )

    def test_report_includes_zero_balances(self):

        rows = get_stock_rows(
            show_zero=True
        )

        self.assertEqual(
            len(rows),
            5,
        )

        zero_rows = [
            row
            for row in rows
            if row["total"] == 0
        ]

        self.assertEqual(
            len(zero_rows),
            3,
        )

    def test_report_filters_warehouse_and_product(self):

        response = self.client.get(
            self.url,
            {
                "warehouse": self.external.pk,
                "product": self.product.pk,
            },
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        rows = response.context["rows"]

        self.assertEqual(len(rows), 1)

        self.assertEqual(
            rows[0]["total"],
            Decimal("24"),
        )

        self.assertEqual(
            rows[0]["warehouse_code"],
            "WH-EXT",
        )

        self.assertEqual(
            rows[0]["product_code"],
            "FC12N",
        )

    def test_report_groups_multiple_pallets(self):

        pallet = Pallet.objects.create(
            code="T-STOCK-TEST",
            product=self.product,
        )

        register_movement(
            movement_type=(
                StockMovement.MovementType.RECEIPT
            ),
            pallet=pallet,
            quantity=Decimal("6"),
            destination_warehouse=self.external,
            movement_at=timezone.now(),
            user=self.operator,
            idempotency_key=uuid.uuid4(),
        )

        rows = get_stock_rows(
            warehouse=self.external,
            product=self.product,
        )

        self.assertEqual(
            len(rows),
            1,
        )

        self.assertEqual(
            rows[0]["total"],
            Decimal("30"),
        )

    def test_management_can_view_and_export(self):

        self.client.force_login(
            self.management
        )

        response = self.client.get(self.url)

        self.assertEqual(
            response.status_code,
            200,
        )

        response = self.client.get(
            self.export_url
        )

        self.assertEqual(
            response.status_code,
            200,
        )

    def test_operator_cannot_view_or_export(self):

        self.client.force_login(
            self.operator
        )

        response = self.client.get(self.url)

        self.assertEqual(
            response.status_code,
            403,
        )

        response = self.client.get(
            self.export_url
        )

        self.assertEqual(
            response.status_code,
            403,
        )

    def test_report_requires_login(self):

        self.client.logout()

        for url in (self.url, self.export_url):

            response = self.client.get(url)

            self.assertEqual(
                response.status_code,
                302,
            )

    def test_excel_export_preserves_filters(self):

        response = self.client.get(
            self.export_url,
            {
                "warehouse": self.external.pk,
                "product": self.product.pk,
            },
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertEqual(
            response["Content-Disposition"],
            'attachment; filename="existencias.xlsx"',
        )

        self.assertEqual(
            response["Content-Type"],
            "application/vnd.openxmlformats-"
            "officedocument.spreadsheetml.sheet",
        )

        workbook = load_workbook(
            BytesIO(response.content)
        )

        sheet = workbook["Existencias"]

        self.assertEqual(
            sheet.max_row,
            2,
        )

        self.assertEqual(
            sheet["A1"].value,
            "Código almacén",
        )

        self.assertEqual(
            sheet["A2"].value,
            "WH-EXT",
        )

        self.assertEqual(
            sheet["C2"].value,
            "FC12N",
        )

        self.assertEqual(
            sheet["E2"].value,
            24,
        )

        self.assertEqual(
            sheet["E2"].data_type,
            "n",
        )

        workbook.close()

    def test_invalid_filters_are_rejected(self):

        data = {
            "warehouse": "invalid",
        }

        response = self.client.get(
            self.url,
            data,
        )

        self.assertIn(
            "warehouse",
            response.context["form"].errors,
        )

        self.assertEqual(
            response.context["rows"],
            [],
        )

        response = self.client.get(
            self.export_url,
            data,
        )

        self.assertEqual(
            response.status_code,
            400,
        )

    def test_excel_preserves_text_as_text(self):

        Product.objects.filter(
            pk=self.product.pk
        ).update(
            name="=1+1"
        )

        response = self.client.get(
            self.export_url,
            {
                "product": self.product.pk,
            },
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        workbook = load_workbook(
            BytesIO(response.content)
        )

        sheet = workbook["Existencias"]

        self.assertEqual(
            sheet["D2"].value,
            "=1+1",
        )

        self.assertEqual(
            sheet["D2"].data_type,
            "s",
        )

        workbook.close()

class ShipmentSelectorTests(TestCase):

    @classmethod
    def setUpTestData(cls):

        call_command(
            "seed_demo",
            stdout=StringIO(),
        )

        cls.operator = (
            get_user_model().objects.get(
                username="operador"
            )
        )

        cls.open_order = PurchaseOrder.objects.get(
            number="PO-310"
        )

        cls.fulfilled_order = PurchaseOrder.objects.get(
            number="PO-305"
        )

        cls.cancelled_order = PurchaseOrder.objects.create(
            number="PO-CANCEL-TEST",
            customer="Cliente de prueba",
            status=PurchaseOrder.Status.CANCELLED,
        )

        cls.movement = StockMovement.objects.get(
            purchase_order=cls.fulfilled_order,
            movement_type=StockMovement.MovementType.SHIPMENT,
        )

        cls.url = reverse(
            "inventory:movement_create"
        )

    def setUp(self):

        self.client.force_login(
            self.operator
        )

    def shipment_data(self):

        movement = self.movement

        return {
            "movement_type": movement.movement_type,
            "pallet": movement.pallet_id,
            "quantity": str(movement.quantity),
            "source_warehouse": movement.source_warehouse_id,
            "purchase_order": movement.purchase_order_id,
            "movement_at": timezone.localtime(
                movement.movement_at
            ).strftime("%Y-%m-%dT%H:%M"),
            "reference": movement.reference,
            "idempotency_key": str(
                movement.idempotency_key
            ),
        }

    def test_new_form_shows_only_open_orders(self):

        form = MovementForm(
            user=self.operator
        )

        orders = form.fields[
            "purchase_order"
        ].queryset

        self.assertEqual(
            list(orders),
            [self.open_order],
        )

    def test_fulfilled_order_accepts_valid_retry(self):

        initial_count = (
            StockMovement.objects.count()
        )

        response = self.client.post(
            self.url,
            self.shipment_data(),
        )

        self.assertRedirects(
            response,
            self.url,
        )

        self.assertEqual(
            StockMovement.objects.count(),
            initial_count,
        )

        balance = StockBalance.objects.get(
            pallet=self.movement.pallet,
            warehouse=self.movement.source_warehouse,
        )

        self.assertEqual(
            balance.quantity,
            Decimal("20"),
        )

    def test_fulfilled_order_rejects_new_operation(self):

        data = self.shipment_data()

        data["idempotency_key"] = str(
            uuid.uuid4()
        )

        initial_count = (
            StockMovement.objects.count()
        )

        response = self.client.post(
            self.url,
            data,
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertIn(
            "purchase_order",
            response.context["form"].errors,
        )

        self.assertEqual(
            StockMovement.objects.count(),
            initial_count,
        )

    def test_retry_with_modified_quantity_is_rejected(self):

        data = self.shipment_data()

        data["quantity"] = "10"

        initial_count = (
            StockMovement.objects.count()
        )

        response = self.client.post(
            self.url,
            data,
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertTrue(
            response.context["form"].non_field_errors()
        )

        self.assertEqual(
            StockMovement.objects.count(),
            initial_count,
        )
