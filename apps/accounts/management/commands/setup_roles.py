from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand
from django.db import transaction
from django.db.models import Q

from apps.accounts.roles import (
    OPERATOR,
    SUPERVISOR,
    MANAGEMENT,
)

#CLASE DE COMANDOS ADMINISTRATIVOS
class Command(BaseCommand):

    help = "Configura los roles y permisos del sistema."

    @transaction.atomic
    def handle(self, *args, **options):

        operator_permissions = {
            "inventory": [
                "view_product",
                "view_warehouse",
                "view_pallet",
                "add_pallet",
                "add_stockmovement",
                "view_stockbalance",
            ],
            "orders": [
                "view_purchaseorder",
                "view_purchaseorderline",
            ],
            "production": [
                "view_productionprocess",
            ],
        }

        supervisor_permissions = {
            "inventory": [
                "view_product",
                "view_warehouse",
                "view_pallet",
                "add_pallet",
                "add_stockmovement",
                "view_stockmovement",
                "view_stockbalance",
                "add_product",
                "change_product",
                "add_warehouse",
                "change_warehouse",
            ],
            "orders": [
                "view_purchaseorder",
                "add_purchaseorder",
                "change_purchaseorder",
                "view_purchaseorderline",
                "add_purchaseorderline",
                "change_purchaseorderline",
            ],
            "production": [
                "view_productionprocess",
            ],
        }

        management_permissions = {
            "inventory": [
                "view_product",
                "view_warehouse",
                "view_pallet",
                "view_stockmovement",
                "view_stockbalance",
            ],
            "orders": [
                "view_purchaseorder",
                "view_purchaseorderline",
            ],
            "production": [
                "view_productionprocess",
            ],
        }

        roles = {
            OPERATOR: operator_permissions,
            SUPERVISOR: supervisor_permissions,
            MANAGEMENT: management_permissions,
        }

        for role_name, permissions in roles.items():

            group, created = Group.objects.get_or_create(
                name=role_name
            )

            query = Q()

            for app_label, codenames in permissions.items():
                query |= Q(
                    content_type__app_label=app_label,
                    codename__in=codenames,
                )

            group_permissions = Permission.objects.filter(
                query
            )

            group.permissions.set(group_permissions)

            action = "creado" if created else "actualizado"

            self.stdout.write(
                self.style.SUCCESS(
                    f"Rol {role_name} {action} "
                    f"con {group_permissions.count()} permisos."
                )
            )

        self.stdout.write(
            self.style.SUCCESS(
                "Roles configurados correctamente."
            )
        )
