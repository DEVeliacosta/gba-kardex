from decimal import Decimal

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import TestCase
from django.urls import reverse

from apps.accounts.roles import (
    OPERATOR,
    SUPERVISOR,
    MANAGEMENT,
)

from apps.inventory.models import Product

from .models import (
    PurchaseOrder,
    PurchaseOrderLine,
)


class PurchaseOrderTests(TestCase):

    def setUp(self):

        self.supervisor = (
            get_user_model().objects.create_user(
                username="order_supervisor",
                password="test_password",
            )
        )

        group = Group.objects.create(
            name=SUPERVISOR
        )

        self.supervisor.groups.add(group)

        self.product = Product.objects.create(
            code="ORDER-TEST",
            name="Producto de prueba",
            cut=Product.Cut.WHOLE,
            sugar=Product.Sugar.NATURAL,
            presentation=Product.Presentation.BUCKET_30,
            unit=Product.Unit.BUCKET,
        )

        self.client.force_login(self.supervisor)

    def order_data(self):

        return {
            "number": "PO-TEST-001",
            "customer": "Cliente de prueba",

            "lines-TOTAL_FORMS": "1",
            "lines-INITIAL_FORMS": "0",
            "lines-MIN_NUM_FORMS": "1",
            "lines-MAX_NUM_FORMS": "20",

            "lines-0-product": self.product.pk,
            "lines-0-quantity": "30",
        }

    def test_create_order_with_lines(self):

        response = self.client.post(
            reverse("orders:order_create"),
            self.order_data(),
        )

        order = PurchaseOrder.objects.get(
            number="PO-TEST-001"
        )

        self.assertRedirects(
            response,
            reverse(
                "orders:order_detail",
                args=[order.pk],
            ),
        )

        self.assertEqual(
            order.status,
            PurchaseOrder.Status.OPEN,
        )

        self.assertEqual(
            order.lines.count(),
            1,
        )

        self.assertEqual(
            order.lines.get().quantity,
            Decimal("30"),
        )

    def test_order_requires_lines(self):

        data = self.order_data()

        data["lines-TOTAL_FORMS"] = "0"

        data.pop("lines-0-product")
        data.pop("lines-0-quantity")

        response = self.client.post(
            reverse("orders:order_create"),
            data,
        )

        self.assertEqual(response.status_code, 200)

        self.assertEqual(
            PurchaseOrder.objects.count(),
            0,
        )

    def test_duplicate_products_are_rejected(self):

        data = self.order_data()

        data.update({
            "lines-TOTAL_FORMS": "2",
            "lines-1-product": self.product.pk,
            "lines-1-quantity": "10",
        })

        response = self.client.post(
            reverse("orders:order_create"),
            data,
        )

        self.assertEqual(response.status_code, 200)

        self.assertTrue(
            response.context["formset"].non_form_errors()
        )

        self.assertEqual(
            PurchaseOrder.objects.count(),
            0,
        )

    def test_supervisor_can_cancel_open_order(self):

        order = PurchaseOrder.objects.create(
            number="PO-CANCEL",
            customer="Cliente de prueba",
        )

        PurchaseOrderLine.objects.create(
            order=order,
            product=self.product,
            quantity=Decimal("30"),
        )

        response = self.client.post(
            reverse(
                "orders:order_cancel",
                args=[order.pk],
            )
        )

        order.refresh_from_db()

        self.assertEqual(
            order.status,
            PurchaseOrder.Status.CANCELLED,
        )

        self.assertRedirects(
            response,
            reverse(
                "orders:order_detail",
                args=[order.pk],
            ),
        )

        self.assertEqual(
            PurchaseOrder.objects.count(),
            1,
        )

        self.assertEqual(
            order.lines.count(),
            1,
        )

    def test_management_cannot_create_order(self):

        user = get_user_model().objects.create_user(
            username="order_management",
            password="test_password",
        )

        group = Group.objects.create(
            name=MANAGEMENT
        )

        user.groups.add(group)

        self.client.force_login(user)

        response = self.client.get(
            reverse("orders:order_list")
        )

        self.assertEqual(response.status_code, 200)

        response = self.client.post(
            reverse("orders:order_create"),
            self.order_data(),
        )

        self.assertEqual(response.status_code, 403)

        self.assertEqual(
            PurchaseOrder.objects.count(),
            0,
        )

    def test_operator_cannot_manage_orders(self):

        user = get_user_model().objects.create_user(
            username="order_operator",
            password="test_password",
        )

        group = Group.objects.create(
            name=OPERATOR
        )

        user.groups.add(group)

        self.client.force_login(user)

        response = self.client.get(
            reverse("orders:order_list")
        )

        self.assertEqual(response.status_code, 403)

    def test_product_options_include_name_and_unit(self):

        response = self.client.get(
            reverse("orders:order_create")
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertContains(
            response,
            f"{self.product.name} [{self.product.code}]",
        )

        self.assertContains(
            response,
            f'data-unit="{self.product.get_unit_display()}"',
        )

