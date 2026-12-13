from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView


urlpatterns = [

    path("admin/", admin.site.urls),

    path(
        "accounts/",
        include("apps.accounts.urls"),
    ),

    path(
    "inventory/",
    include("apps.inventory.urls"),
    ),

    path(
        "",
        RedirectView.as_view(
            pattern_name="accounts:dashboard",
            permanent=False,
        ),
        name="home",
    ),

    path(
    "orders/",
    include("apps.orders.urls"),
    ),

]