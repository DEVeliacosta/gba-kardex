from django.urls import path

from . import views


app_name = "inventory"


urlpatterns = [

    path(
        "movements/create/",
        views.movement_create,
        name="movement_create",
    ),

]
