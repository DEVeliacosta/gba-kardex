OPERATOR = "Operador"
SUPERVISOR = "Supervisor"
MANAGEMENT = "Gerencia"


def has_role(user, *roles):
    if not user.is_authenticated or not user.is_active:
        return False

    if user.is_superuser:
        return True

    return user.groups.filter(name__in=roles).exists()
