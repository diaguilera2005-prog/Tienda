import hmac

from django import forms
from django.conf import settings
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.contrib.auth.models import User

from .models import Order, ProductReview


class CustomLoginForm(AuthenticationForm):
    username = forms.CharField(
        label="Usuario o correo",
        widget=forms.TextInput(
            attrs={"autofocus": True, "placeholder": "Usuario o correo"}
        ),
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
    admin_secret_key = forms.CharField(
        required=False,
        label="Clave de administrador (opcional)",
        widget=forms.PasswordInput(
            attrs={
                "autocomplete": "off",
                "placeholder": "Solo si eres administrador",
            }
        ),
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

    def clean_admin_secret_key(self):
        secret = (self.cleaned_data.get("admin_secret_key") or "").strip()
        expected = getattr(settings, "PANEL_ADMIN_REGISTER_KEY", "") or ""

        if not secret:
            return ""

        if not expected or not hmac.compare_digest(secret, expected):
            raise forms.ValidationError("Clave de administrador incorrecta.")

        return secret

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = (self.cleaned_data.get("email") or "").strip()
        user.first_name = (self.cleaned_data.get("first_name") or "").strip()
        user.last_name = (self.cleaned_data.get("last_name") or "").strip()

        if self.cleaned_data.get("admin_secret_key"):
            user.is_staff = True
            # Descomenta si también quieres acceso al /admin/ de Django:
            # user.is_superuser = True

        if commit:
            user.save()
        return user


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
                attrs={
                    "rows": 3,
                    "placeholder": "Cuéntanos cómo fue tu experiencia...",
                }
            )
        }
