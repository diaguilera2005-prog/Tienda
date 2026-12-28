from django.urls import path
from . import views

app_name = "panel"

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("productos/nuevo/", views.product_create, name="product_create"),
    path("productos/<int:pk>/editar/", views.product_edit, name="product_edit"),
    path("productos/<int:pk>/toggle/", views.product_toggle_active, name="product_toggle"),
    path("productos/<int:pk>/eliminar/", views.product_delete, name="product_delete"),
    path("pedidos/<int:pk>/", views.order_manage, name="order_manage"),
]
