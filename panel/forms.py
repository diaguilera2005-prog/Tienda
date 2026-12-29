from django import forms
from stores.models import Order, Product

CATEGORY_CHOICES = [
    ("", "Selecciona una categoría..."),
    ("escritorio", "Computadores de escritorio"),
    ("tv", "TV"),
    ("juegos", "Juegos"),
    ("accesorios", "Accesorios"),
    ("consolas", "Consolas"),
    ("smartphones", "Smartphones"),
    ("notebooks", "Notebooks"),
    ("audio", "Audio"),
]


class MultiFileInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultipleImageField(forms.FileField):
    def __init__(self, *args, **kwargs):
        kwargs.setdefault("widget", MultiFileInput(attrs={"multiple": True}))
        super().__init__(*args, **kwargs)

    def clean(self, data, initial=None):
        if not data:
            return []
        if not isinstance(data, (list, tuple)):
            data = [data]
        return [super().clean(item, initial) for item in data if item]


class ProductPanelForm(forms.ModelForm):
    category = forms.ChoiceField(
        choices=CATEGORY_CHOICES,
        required=False,
        label="Categoría",
    )
    specs_text = forms.CharField(
        required=False,
        label="Especificaciones técnicas (una por línea: Clave: Valor)",
        widget=forms.Textarea(
            attrs={
                "rows": 8,
                "placeholder": (
                    "[Especificaciones Generales]\n"
                    "Marca: Lenovo\n"
                    "Modelo: LOQ Gen 10\n"
                    "[Especificaciones del Procesador]\n"
                    "Procesador: AMD Ryzen 7"
                ),
            }
        ),
    )
    gallery_images = MultipleImageField(
        required=False,
        label="Imágenes adicionales del producto",
    )

    class Meta:
        model = Product
        fields = ["name", "description", "price", "stock", "image", "is_active"]


class OrderShippingForm(forms.ModelForm):
    class Meta:
        model = Order
        fields = ["status", "shipping_carrier", "tracking_code", "shipping_notes"]
        labels = {
            "status": "Estado del pedido",
            "shipping_carrier": "Courier / Transporte",
            "tracking_code": "Código de seguimiento",
            "shipping_notes": "Notas de envío",
        }
        widgets = {
            "shipping_notes": forms.Textarea(
                attrs={
                    "rows": 3,
                    "placeholder": "Ej: Despachado por Starken, entrega estimada 2 días...",
                }
            )
        }
