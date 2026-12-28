from django.urls import path
from . import views

app_name = "stores"

urlpatterns = [
    path("", views.catalog, name="catalog"),
    path("producto/<slug:slug>/", views.product_detail, name="product_detail"),
    path("carrito/", views.cart_view, name="cart"),
    path("carrito/agregar/<int:product_id>/", views.cart_add, name="cart_add"),
    path("carrito/actualizar/<int:product_id>/", views.cart_update, name="cart_update"),
    path("checkout/", views.checkout, name="checkout"),
    path("pago/<int:order_id>/", views.payment_gateway, name="payment_gateway"),
    path("pago/webpay/<int:order_id>/", views.webpay_gateway, name="webpay_gateway"),
    path("perfil/pedidos/", views.profile_orders, name="profile_orders"),
    path("perfil/pedidos/<int:order_id>/", views.order_detail, name="order_detail"),
    path("cuenta/login/", views.login_view, name="login"),
    path("cuenta/logout/", views.logout_view, name="logout"),
    path("cuenta/registro/", views.register, name="register"),
]
