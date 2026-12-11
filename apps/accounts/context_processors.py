from .roles import (
    OPERATOR,
    SUPERVISOR,
    MANAGEMENT,
    has_role,
)


def user_permissions(request):

    user = request.user

    return {
        "can_capture": has_role(
            user, OPERATOR, SUPERVISOR
        ),
        "can_adjust": has_role(
            user, SUPERVISOR
        ),
        "can_view_reports": has_role(
            user, SUPERVISOR, MANAGEMENT
        ),
        "can_manage_orders": has_role(
            user, SUPERVISOR
        ),
        "can_view_orders": has_role(
            user, SUPERVISOR, MANAGEMENT
        ),
        "can_manage_catalogs": has_role(
            user, SUPERVISOR
        ),
    }
