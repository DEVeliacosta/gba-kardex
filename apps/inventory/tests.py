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

from datetime import timedelta

from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction

from apps.orders.models import (
    PurchaseOrder,
    PurchaseOrderLine,
)

from apps.production.models import ProductionProcess

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from django.db import connections, close_old_connections
from django.test import TransactionTestCase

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
class BusinessRuleTests(TestCase):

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

        cls.fresh_pallet = Pallet.objects.get(
            code="T-001"
        )

        cls.iqf_pallet = Pallet.objects.get(
            code="T-090"
        )

        cls.semi_pallet = Pallet.objects.get(
            code="T-101"
        )

        cls.finished_pallet = Pallet.objects.get(
            code="T-102"
        )

        cls.fresh = Warehouse.objects.get(
            code="WH-FRESH"
        )

        cls.semi = Warehouse.objects.get(
            code="WH-SEMI"
        )

        cls.internal = Warehouse.objects.get(
            code="WH-INT"
        )

        cls.external = Warehouse.objects.get(
            code="WH-EXT"
        )

        cls.order = PurchaseOrder.objects.get(
            number="PO-310"
        )

    def register(
        self,
        movement_type,
        pallet,
        quantity,
        **kwargs,
    ):

        kwargs.setdefault("user", self.operator)

        kwargs.setdefault(
            "idempotency_key",
            uuid.uuid4(),
        )

        kwargs.setdefault(
            "movement_at",
            timezone.now(),
        )

        return register_movement(
            movement_type=movement_type,
            pallet=pallet,
            quantity=quantity,
            **kwargs,
        )

    def get_quantity(self, pallet, warehouse):

        balance = StockBalance.objects.filter(
            pallet=pallet,
            warehouse=warehouse,
        ).first()

        if balance is None:
            return Decimal("0")

        return balance.quantity

    def start_process(self):

        started_at = timezone.now()

        self.register(
            StockMovement.MovementType.RECEIPT,
            self.fresh_pallet,
            100,
            destination_warehouse=self.fresh,
            movement_at=(
                started_at - timedelta(minutes=10)
            ),
        )

        movement = self.register(
            StockMovement.MovementType.PRODUCTION_OUT,
            self.fresh_pallet,
            100,
            source_warehouse=self.fresh,
            production_reference="PROD-AUDIT-001",
            movement_at=started_at,
        )

        return movement, started_at

    def test_production_out_sets_start_time(self):

        movement, started_at = self.start_process()

        process = ProductionProcess.objects.get(
            reference="PROD-AUDIT-001"
        )

        self.assertEqual(
            process.started_at,
            started_at,
        )

        self.assertEqual(
            movement.movement_at,
            process.started_at,
        )

        self.assertEqual(
            movement.production_process_id,
            process.pk,
        )

        self.assertIsNone(
            process.finished_at
        )

        self.assertEqual(
            self.get_quantity(
                self.fresh_pallet,
                self.fresh,
            ),
            Decimal("0"),
        )

    def test_production_in_sets_finish_time(self):

        _, started_at = self.start_process()

        finished_at = (
            started_at + timedelta(hours=2)
        )

        movement = self.register(
            StockMovement.MovementType.PRODUCTION_IN,
            self.finished_pallet,
            10,
            destination_warehouse=self.internal,
            production_reference="PROD-AUDIT-001",
            movement_at=finished_at,
        )

        process = ProductionProcess.objects.get(
            reference="PROD-AUDIT-001"
        )

        self.assertEqual(
            process.finished_at,
            finished_at,
        )

        self.assertEqual(
            movement.movement_at,
            process.finished_at,
        )

        self.assertTrue(
            process.is_finished
        )

        self.assertEqual(
            process.duration,
            timedelta(hours=2),
        )

        self.assertEqual(
            self.get_quantity(
                self.finished_pallet,
                self.internal,
            ),
            Decimal("10"),
        )

    def test_inconsistent_production_times_are_rejected(self):

        _, started_at = self.start_process()

        finished_at = (
            started_at + timedelta(hours=2)
        )

        with self.assertRaises(ValidationError):

            self.register(
                StockMovement.MovementType.PRODUCTION_IN,
                self.finished_pallet,
                10,
                destination_warehouse=self.internal,
                production_reference="PROD-AUDIT-001",
                movement_at=(
                    started_at - timedelta(minutes=1)
                ),
            )

        process = ProductionProcess.objects.get(
            reference="PROD-AUDIT-001"
        )

        self.assertIsNone(
            process.finished_at
        )

        self.register(
            StockMovement.MovementType.PRODUCTION_IN,
            self.finished_pallet,
            10,
            destination_warehouse=self.internal,
            production_reference="PROD-AUDIT-001",
            movement_at=finished_at,
        )

        initial_count = (
            StockMovement.objects.count()
        )

        with self.assertRaises(ValidationError):

            self.register(
                StockMovement.MovementType.PRODUCTION_IN,
                self.finished_pallet,
                5,
                destination_warehouse=self.internal,
                production_reference="PROD-AUDIT-001",
                movement_at=(
                    finished_at + timedelta(minutes=30)
                ),
            )

        process.refresh_from_db()

        self.assertEqual(
            process.finished_at,
            finished_at,
        )

        self.assertEqual(
            StockMovement.objects.count(),
            initial_count,
        )

        self.assertEqual(
            self.get_quantity(
                self.finished_pallet,
                self.internal,
            ),
            Decimal("10"),
        )

    def test_iqf_operational_time_rules(self):

        initial_count = (
            StockMovement.objects.count()
        )

        with self.assertRaises(ValidationError):

            self.register(
                StockMovement.MovementType.IQF_IN,
                self.iqf_pallet,
                5,
                destination_warehouse=self.internal,
                movement_at=timezone.now(),
            )

        self.assertEqual(
            StockMovement.objects.count(),
            initial_count,
        )

        self.assertEqual(
            self.get_quantity(
                self.iqf_pallet,
                self.internal,
            ),
            Decimal("20"),
        )

        movement = self.register(
            StockMovement.MovementType.IQF_IN,
            self.iqf_pallet,
            5,
            destination_warehouse=self.internal,
            movement_at=None,
        )

        self.assertIsNone(
            movement.movement_at
        )

        self.assertIsNotNone(
            movement.created_at
        )

        started_at = timezone.now()

        outgoing = self.register(
            StockMovement.MovementType.PRODUCTION_OUT,
            self.iqf_pallet,
            5,
            source_warehouse=self.internal,
            production_reference="PROD-IQF-AUDIT",
            movement_at=started_at,
        )

        self.assertEqual(
            outgoing.production_process.started_at,
            started_at,
        )

        self.assertEqual(
            self.get_quantity(
                self.iqf_pallet,
                self.internal,
            ),
            Decimal("20"),
        )

    def test_semi_finished_can_return_to_production(self):

        _, started_at = self.start_process()

        finished_at = (
            started_at + timedelta(hours=2)
        )

        self.register(
            StockMovement.MovementType.PRODUCTION_IN,
            self.semi_pallet,
            50,
            destination_warehouse=self.semi,
            production_reference="PROD-AUDIT-001",
            movement_at=finished_at,
        )

        self.assertEqual(
            self.get_quantity(
                self.semi_pallet,
                self.semi,
            ),
            Decimal("50"),
        )

        semi_rows = get_stock_rows(
            warehouse=self.semi,
            product=self.semi_pallet.product,
        )

        self.assertEqual(
            semi_rows[0]["total"],
            Decimal("50"),
        )

        for warehouse in (
            self.internal,
            self.external,
        ):

            self.assertEqual(
                get_stock_rows(
                    warehouse=warehouse,
                    product=self.semi_pallet.product,
                ),
                [],
            )

        returned_at = (
            finished_at + timedelta(hours=1)
        )

        movement = self.register(
            StockMovement.MovementType.PRODUCTION_OUT,
            self.semi_pallet,
            50,
            source_warehouse=self.semi,
            production_reference="PROD-SEMI-AUDIT",
            movement_at=returned_at,
        )

        self.assertEqual(
            self.get_quantity(
                self.semi_pallet,
                self.semi,
            ),
            Decimal("0"),
        )

        self.assertEqual(
            movement.production_process.started_at,
            returned_at,
        )

        self.assertIsNone(
            movement.production_process.finished_at
        )

    def test_shipment_with_insufficient_stock(self):

        initial_count = (
            StockMovement.objects.count()
        )

        with self.assertRaises(ValidationError):

            self.register(
                StockMovement.MovementType.SHIPMENT,
                self.finished_pallet,
                30,
                source_warehouse=self.external,
                purchase_order=self.order,
            )

        self.order.refresh_from_db()

        self.assertEqual(
            self.order.status,
            PurchaseOrder.Status.OPEN,
        )

        self.assertEqual(
            self.get_quantity(
                self.finished_pallet,
                self.external,
            ),
            Decimal("24"),
        )

        self.assertEqual(
            StockMovement.objects.count(),
            initial_count,
        )

    def test_cancelled_order_rejects_shipments(self):

        self.client.force_login(
            self.supervisor
        )

        response = self.client.post(
            reverse(
                "orders:order_cancel",
                args=[self.order.pk],
            )
        )

        self.assertEqual(
            response.status_code,
            302,
        )

        self.order.refresh_from_db()

        self.assertEqual(
            self.order.status,
            PurchaseOrder.Status.CANCELLED,
        )

        initial_count = (
            StockMovement.objects.count()
        )

        with self.assertRaises(ValidationError):

            self.register(
                StockMovement.MovementType.SHIPMENT,
                self.finished_pallet,
                10,
                source_warehouse=self.external,
                purchase_order=self.order,
            )

        self.assertTrue(
            PurchaseOrder.objects.filter(
                pk=self.order.pk
            ).exists()
        )

        self.assertEqual(
            self.order.lines.count(),
            1,
        )

        self.assertEqual(
            StockMovement.objects.count(),
            initial_count,
        )

        self.assertEqual(
            self.get_quantity(
                self.finished_pallet,
                self.external,
            ),
            Decimal("24"),
        )

    def test_partial_and_complete_order_fulfillment(self):

        self.register(
            StockMovement.MovementType.SHIPMENT,
            self.finished_pallet,
            10,
            source_warehouse=self.external,
            purchase_order=self.order,
        )

        self.order.refresh_from_db()

        self.assertEqual(
            self.order.status,
            PurchaseOrder.Status.OPEN,
        )

        self.assertEqual(
            self.get_quantity(
                self.finished_pallet,
                self.external,
            ),
            Decimal("14"),
        )

        self.register(
            StockMovement.MovementType.ADJUSTMENT_IN,
            self.finished_pallet,
            6,
            destination_warehouse=self.external,
            user=self.supervisor,
            reason="Ajuste de prueba automatizada",
        )

        self.register(
            StockMovement.MovementType.SHIPMENT,
            self.finished_pallet,
            20,
            source_warehouse=self.external,
            purchase_order=self.order,
        )

        self.order.refresh_from_db()

        self.assertEqual(
            self.order.status,
            PurchaseOrder.Status.FULFILLED,
        )

        self.assertEqual(
            self.get_quantity(
                self.finished_pallet,
                self.external,
            ),
            Decimal("0"),
        )

    def test_shipment_cannot_exceed_requested_quantity(self):

        order = PurchaseOrder.objects.create(
            number="PO-AUDIT-001",
            customer="Cliente de prueba",
        )

        PurchaseOrderLine.objects.create(
            order=order,
            product=self.finished_pallet.product,
            quantity=Decimal("5"),
        )

        initial_count = (
            StockMovement.objects.count()
        )

        with self.assertRaises(ValidationError):

            self.register(
                StockMovement.MovementType.SHIPMENT,
                self.finished_pallet,
                6,
                source_warehouse=self.external,
                purchase_order=order,
            )

        order.refresh_from_db()

        self.assertEqual(
            order.status,
            PurchaseOrder.Status.OPEN,
        )

        self.assertEqual(
            StockMovement.objects.count(),
            initial_count,
        )

        self.assertEqual(
            self.get_quantity(
                self.finished_pallet,
                self.external,
            ),
            Decimal("24"),
        )
    def test_order_with_shipments_cannot_be_cancelled(self):

        self.register(
            StockMovement.MovementType.SHIPMENT,
            self.finished_pallet,
            10,
            source_warehouse=self.external,
            purchase_order=self.order,
        )

        self.client.force_login(
            self.supervisor
        )

        response = self.client.post(
            reverse(
                "orders:order_cancel",
                args=[self.order.pk],
            )
        )

        self.assertEqual(
            response.status_code,
            302,
        )

        self.order.refresh_from_db()

        self.assertEqual(
            self.order.status,
            PurchaseOrder.Status.OPEN,
        )

        self.assertEqual(
            StockMovement.objects.filter(
                purchase_order=self.order,
                movement_type=(
                    StockMovement.MovementType.SHIPMENT
                ),
            ).count(),
            1,
        )

        self.assertEqual(
            self.get_quantity(
                self.finished_pallet,
                self.external,
            ),
            Decimal("14"),
        )
    def test_adjustments_require_role_and_reason(self):

        initial_count = (
            StockMovement.objects.count()
        )

        with self.assertRaises(PermissionDenied):

            self.register(
                StockMovement.MovementType.ADJUSTMENT_OUT,
                self.finished_pallet,
                4,
                source_warehouse=self.external,
                reason="Ajuste sin autorización",
            )

        with self.assertRaises(ValidationError):

            self.register(
                StockMovement.MovementType.ADJUSTMENT_OUT,
                self.finished_pallet,
                4,
                source_warehouse=self.external,
                user=self.supervisor,
                reason="",
            )

        self.assertEqual(
            StockMovement.objects.count(),
            initial_count,
        )

        movement = self.register(
            StockMovement.MovementType.ADJUSTMENT_OUT,
            self.finished_pallet,
            4,
            source_warehouse=self.external,
            user=self.supervisor,
            reason="Corrección por conteo físico",
        )

        self.assertEqual(
            movement.created_by_id,
            self.supervisor.pk,
        )

        self.assertIsNotNone(
            movement.created_at
        )

        self.assertTrue(
            timezone.is_aware(
                movement.created_at
            )
        )

        self.assertEqual(
            movement.reason,
            "Corrección por conteo físico",
        )

        self.assertEqual(
            StockMovement.objects.count(),
            initial_count + 1,
        )

        self.assertEqual(
            self.get_quantity(
                self.finished_pallet,
                self.external,
            ),
            Decimal("20"),
        )

class MovementHistoryTests(TestCase):

    @classmethod
    def setUpTestData(cls):

        call_command(
            "seed_demo",
            stdout=StringIO(),
        )

        cls.movement = StockMovement.objects.get(
            pallet__code="T-001",
            movement_type=(
                StockMovement.MovementType.RECEIPT
            ),
        )

    def test_registered_movement_cannot_be_modified(self):

        original_quantity = (
            self.movement.quantity
        )

        with self.assertRaises(IntegrityError):

            with transaction.atomic():

                StockMovement.objects.filter(
                    pk=self.movement.pk
                ).update(
                    quantity=Decimal("999")
                )

        self.movement.refresh_from_db()

        self.assertEqual(
            self.movement.quantity,
            original_quantity,
        )

    def test_registered_movement_cannot_be_deleted(self):

        initial_count = (
            StockMovement.objects.count()
        )

        with self.assertRaises(IntegrityError):

            with transaction.atomic():

                StockMovement.objects.filter(
                    pk=self.movement.pk
                ).delete()

        self.assertTrue(
            StockMovement.objects.filter(
                pk=self.movement.pk
            ).exists()
        )

        self.assertEqual(
            StockMovement.objects.count(),
            initial_count,
        )

class ConcurrencyTests(TransactionTestCase):

    def setUp(self):

        call_command(
            "seed_demo",
            stdout=StringIO(),
        )

        self.supervisor = (
            get_user_model().objects.get(
                username="supervisor"
            )
        )

        self.pallet = Pallet.objects.get(
            code="T-102"
        )

        self.warehouse = Warehouse.objects.get(
            code="WH-EXT"
        )

    def get_quantity(self):

        return StockBalance.objects.get(
            pallet=self.pallet,
            warehouse=self.warehouse,
        ).quantity

    def run_concurrently(self, operation):

        barrier = Barrier(2)

        def worker(index):

            close_old_connections()

            try:

                barrier.wait(timeout=10)

                with transaction.atomic():

                    with connections["default"].cursor() as cursor:

                        cursor.execute(
                            "SET LOCAL lock_timeout = '5s'"
                        )

                    return operation(index)

            finally:

                connections.close_all()

        with ThreadPoolExecutor(
            max_workers=2
        ) as executor:

            futures = [
                executor.submit(worker, index)
                for index in range(2)
            ]

            return [
                future.result(timeout=20)
                for future in futures
            ]
    def test_concurrent_movements_cannot_create_negative_stock(self):

        initial_count = StockMovement.objects.count()

        def operation(index):

            try:

                movement = register_movement(
                    movement_type=(
                        StockMovement.MovementType.ADJUSTMENT_OUT
                    ),
                    pallet=self.pallet,
                    quantity=Decimal("20"),
                    source_warehouse=self.warehouse,
                    user=self.supervisor,
                    reason=f"Prueba concurrente {index}",
                    movement_at=timezone.now(),
                    idempotency_key=uuid.uuid4(),
                )

                return ("success", movement.pk)

            except ValidationError as error:

                return ("rejected", str(error))

        results = self.run_concurrently(
            operation
        )

        statuses = [
            result[0]
            for result in results
        ]

        self.assertCountEqual(
            statuses,
            [
                "success",
                "rejected",
            ],
        )

        rejected = next(
            result
            for result in results
            if result[0] == "rejected"
        )

        self.assertIn(
            "Existencia insuficiente",
            rejected[1],
        )

        self.assertEqual(
            self.get_quantity(),
            Decimal("4"),
        )

        self.assertEqual(
            StockMovement.objects.count(),
            initial_count + 1,
        )

    def test_concurrent_duplicate_movement_is_saved_once(self):

        initial_count = StockMovement.objects.count()

        key = uuid.uuid4()

        movement_at = timezone.now()

        def operation(index):

            movement = register_movement(
                movement_type=(
                    StockMovement.MovementType.RECEIPT
                ),
                pallet=self.pallet,
                quantity=Decimal("10"),
                destination_warehouse=self.warehouse,
                user=self.supervisor,
                movement_at=movement_at,
                reference="PRUEBA-CONCURRENCIA",
                idempotency_key=key,
            )

            return movement.pk

        results = self.run_concurrently(
            operation
        )

        self.assertEqual(
            results[0],
            results[1],
        )

        self.assertEqual(
            StockMovement.objects.filter(
                idempotency_key=key
            ).count(),
            1,
        )

        self.assertEqual(
            StockMovement.objects.count(),
            initial_count + 1,
        )

        self.assertEqual(
            self.get_quantity(),
            Decimal("34"),
        )
