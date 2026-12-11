from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import TestCase
from django.urls import reverse

from .roles import OPERATOR, MANAGEMENT


class AuthenticationTests(TestCase):

    def setUp(self):

        self.operator = get_user_model().objects.create_user(
            username="test_operator",
            password="test_password",
        )

        group = Group.objects.create(name=OPERATOR)

        self.operator.groups.add(group)

        self.dashboard_url = reverse(
            "accounts:dashboard"
        )

    def test_dashboard_requires_login(self):

        response = self.client.get(
            self.dashboard_url
        )

        self.assertRedirects(
            response,
            f"{reverse('accounts:login')}?next={self.dashboard_url}",
        )

    def test_operator_can_login(self):

        response = self.client.post(
            reverse("accounts:login"),
            {
                "username": "test_operator",
                "password": "test_password",
            },
        )

        self.assertRedirects(
            response,
            self.dashboard_url,
        )

    def test_operator_dashboard_permissions(self):

        self.client.force_login(self.operator)

        response = self.client.get(
            self.dashboard_url
        )

        self.assertEqual(response.status_code, 200)

        self.assertTrue(
            response.context["can_capture"]
        )

        self.assertFalse(
            response.context["can_adjust"]
        )

        self.assertFalse(
            response.context["can_view_reports"]
        )

    def test_management_dashboard_permissions(self):

        user = get_user_model().objects.create_user(
            username="test_management",
            password="test_password",
        )

        group = Group.objects.create(name=MANAGEMENT)

        user.groups.add(group)

        self.client.force_login(user)

        response = self.client.get(
            self.dashboard_url
        )

        self.assertEqual(response.status_code, 200)

        self.assertFalse(
            response.context["can_capture"]
        )

        self.assertTrue(
            response.context["can_view_reports"]
        )

    def test_user_without_role_is_rejected(self):

        user = get_user_model().objects.create_user(
            username="no_role",
            password="test_password",
        )

        self.client.force_login(user)

        response = self.client.get(
            self.dashboard_url
        )

        self.assertEqual(response.status_code, 403)

    def test_logout(self):

        self.client.force_login(self.operator)

        response = self.client.post(
            reverse("accounts:logout")
        )

        self.assertRedirects(
            response,
            reverse("accounts:login"),
        )

        response = self.client.get(
            self.dashboard_url
        )

        self.assertEqual(response.status_code, 302)
