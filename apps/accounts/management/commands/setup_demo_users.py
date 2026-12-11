from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand
from django.core.management import call_command
from django.db import transaction

from apps.accounts.roles import (
    OPERATOR,
    SUPERVISOR,
    MANAGEMENT,
)


class Command(BaseCommand):

    help = "Crea los usuarios de demostración."

    @transaction.atomic
    def handle(self, *args, **options):
        #Ejecuta otro comando de Django directamente desde python
        call_command("setup_roles")
        #Obtiene el modelo de usuarios que tiene configurado nuestro proyecto Django
        User = get_user_model()

        users = [
            ("operador", "Operador", OPERATOR),
            ("supervisor", "Supervisor", SUPERVISOR),
            ("gerencia", "Gerencia", MANAGEMENT),
        ]

        for username, first_name, role in users:

            user, created = User.objects.get_or_create(
                username=username,
                defaults={
                    "first_name": first_name,
                    "is_active": True,
                    "is_staff": False,
                    "is_superuser": False,
                },
            )

            if created:
                user.set_password("GbaDemo2026!")
                user.save()

            group = Group.objects.get(name=role)

            user.groups.set([group])

            action = "creado" if created else "actualizado"

            self.stdout.write(
                self.style.SUCCESS(
                    f"Usuario {username} {action}."
                )
            )
