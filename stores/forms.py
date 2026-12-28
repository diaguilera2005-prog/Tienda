from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.contrib.auth.models import User

from .models import Order, ProductReview


class CustomLoginForm(AuthenticationForm):
    username = forms.CharField(
        label="Usuario o correo",
        widget=forms.TextInput(attrs={"autofocus": True, "placeholder": "Usuario o correo"}),
    )

    def clean_username(self):
        value = (self.cleaned_data.get("username") or "").strip()
        if "@" in value:
            user = User.objects.filter(email__iexact=value).first()
            if user:
                return user.get_username()
        return value


class RegisterForm(UserCreationForm):
    email = forms.EmailField(required=True, label="Correo electrónico")
    first_name = forms.CharField(required=False, label="Nombre")
    last_name = forms.CharField(required=False, label="Apellido")
    admin_key = forms.CharField(
        required=False,
        label="Clave de registro admin (opcional)",
        widget=forms.PasswordInput(attrs={"autocomplete": "off"}),
    )

    class Meta:
        model = User
        fields = [
            "username",
            "first_name",
            "last_name",
            "email",
            "password1",
            "password2",
        ]


class CheckoutForm(forms.ModelForm):
    class Meta:
        model = Order
        fields = [
            "full_name",
            "email",
            "phone",
            "address",
            "city",
            "region",
            "payment_method",
        ]
        labels = {
            "full_name": "Nombre completo",
            "email": "Correo electrónico",
            "phone": "Teléfono",
            "address": "Dirección",
            "city": "Ciudad / Comuna",
            "region": "Región",
            "payment_method": "Medio de pago",
        }


class ProductReviewForm(forms.ModelForm):
    class Meta:
        model = ProductReview
        fields = ["rating", "comment"]
        labels = {
            "rating": "Calificación",
            "comment": "Comentario",
        }
        widgets = {
            "comment": forms.Textarea(
                attrs={"rows": 3, "placeholder": "Cuéntanos cómo fue tu experiencia..."}
            )
        }
