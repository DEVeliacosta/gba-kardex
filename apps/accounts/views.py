from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import render

from .roles import (
    OPERATOR,
    SUPERVISOR,
    MANAGEMENT,
    has_role,
)


@login_required
def dashboard(request):

    if not has_role(
        request.user,
        OPERATOR,
        SUPERVISOR,
        MANAGEMENT,
    ):
        raise PermissionDenied(
            "El usuario no tiene un rol autorizado."
        )

    return render(
        request,
        "accounts/dashboard.html",
    )
