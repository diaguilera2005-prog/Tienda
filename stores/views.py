from datetime import datetime
from decimal import Decimal
import re

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Avg, Q
from django.middleware.csrf import rotate_token
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_POST

from panel.forms import OrderShippingForm
from .cart import add_to_cart, build_cart_items, clear_cart, set_cart_qty
from .forms import CheckoutForm, CustomLoginForm, ProductReviewForm, RegisterForm
from .models import Order, OrderItem, Product, ProductReview


def _safe_next_url(request):
    next_url = (request.POST.get("next") or request.GET.get("next") or "").strip()
    if next_url.startswith("/") and not next_url.startswith("//"):
        return next_url
    return None


def _luhn_valid(number: str) -> bool:
    digits = [int(ch) for ch in number if ch.isdigit()]
    if not (13 <= len(digits) <= 19):
        return False
    checksum = 0
    parity = len(digits) % 2
    for idx, digit in enumerate(digits):
        if idx % 2 == parity:
            digit *= 2
            if digit > 9:
                digit -= 9
        checksum += digit
    return checksum % 10 == 0


def _exp_valid(exp: str) -> bool:
    match = re.fullmatch(r"(0[1-9]|1[0-2])/(\d{2})", (exp or "").strip())
    if not match:
        return False
    month = int(match.group(1))
    year = 2000 + int(match.group(2))
    now = datetime.now()
    if year < now.year or (year == now.year and month < now.month):
        return False
    return True


CATEGORY_FILTERS = {
    "escritorio": (
        "Computadores de escritorio",
        Q(name__icontains="escritorio")
        | Q(description__icontains="escritorio")
        | Q(name__icontains="desktop")
        | Q(name__icontains="pc gamer")
        | Q(name__icontains="all in one")
        | Q(name__icontains="aio")
        | Q(name__icontains="torre"),
        Q(name__icontains="notebook") | Q(name__icontains="laptop"),
    ),
    "tv": (
        "TV",
        Q(name__icontains="tv")
        | Q(name__icontains="televisor")
        | Q(name__icontains="smart tv")
        | Q(description__icontains="smart tv")
        | Q(description__icontains="uhd 4k"),
        Q(name__icontains="notebook") | Q(name__icontains="consola"),
    ),
    "juegos": (
        "Juegos",
        Q(name__icontains="juego")
        | Q(name__icontains="videojuego")
        | Q(name__icontains="game")
        | Q(description__icontains="categoría: juegos")
        | Q(description__icontains="categoria: juegos"),
        Q(name__icontains="consola") | Q(name__icontains="notebook"),
    ),
    "accesorios": (
        "Accesorios",
        Q(name__icontains="accesorio")
        | Q(name__icontains="mouse")
        | Q(name__icontains="teclado")
        | Q(name__icontains="cargador")
        | Q(name__icontains="cable")
        | Q(name__icontains="adaptador")
        | Q(name__icontains="hub")
        | Q(name__icontains="funda")
        | Q(name__icontains="soporte")
        | Q(name__icontains="control")
        | Q(name__icontains="joystick"),
        Q(name__icontains="notebook") | Q(name__icontains="consola"),
    ),
    "consolas": (
        "Consolas",
        Q(name__icontains="consola")
        | Q(name__icontains="playstation")
        | Q(name__icontains="ps5")
        | Q(name__icontains="xbox")
        | Q(name__icontains="nintendo")
        | Q(name__icontains="switch"),
        None,
    ),
    "smartphones": (
        "Smartphones",
        Q(name__icontains="iphone")
        | Q(name__icontains="galaxy s")
        | Q(name__icontains="smartphone")
        | Q(name__icontains="celular")
        | Q(name__icontains="xiaomi"),
        None,
    ),
    "notebooks": (
        "Notebooks",
        Q(name__icontains="notebook")
        | Q(name__icontains="laptop")
        | Q(name__icontains="macbook")
        | Q(name__icontains="victus")
        | Q(name__icontains="nitro"),
        None,
    ),
    "audio": (
        "Audio",
        Q(name__icontains="audifono")
        | Q(name__icontains="audífono")
        | Q(name__icontains="headset")
        | Q(name__icontains="airpods")
        | Q(name__icontains="parlante")
        | Q(name__icontains="soundbar"),
        None,
    ),
}

CATEGORY_TAG_MAP = {
    "escritorio": "Computadores de escritorio",
    "tv": "TV",
    "juegos": "Juegos",
    "accesorios": "Accesorios",
    "consolas": "Consolas",
    "smartphones": "Smartphones",
    "notebooks": "Notebooks",
    "audio": "Audio",
}


def _detect_product_category_label(product):
    text = product.description or ""
    for line in text.splitlines():
        clean = line.strip()
        lower = clean.lower()
        if lower.startswith("categoría:") or lower.startswith("categoria:"):
            label = clean.split(":", 1)[1].strip()
            if label:
                return label

    name_l = (product.name or "").lower()
    desc_l = text.lower()
    for key, (label, _, _) in CATEGORY_FILTERS.items():
        if key == "escritorio" and (
            "escritorio" in name_l or "desktop" in name_l or "pc gamer" in name_l
        ):
            return label
        if key == "tv" and (
            "tv" in name_l or "televisor" in name_l or "smart tv" in desc_l
        ):
            return label
        if key == "juegos" and ("juego" in name_l or "videojuego" in name_l):
            return label
        if key == "accesorios" and (
            "mouse" in name_l
            or "teclado" in name_l
            or "cargador" in name_l
            or "cable" in name_l
        ):
            return label
        if key == "consolas" and (
            "consola" in name_l
            or "ps5" in name_l
            or "xbox" in name_l
            or "switch" in name_l
        ):
            return label
        if key == "smartphones" and (
            "iphone" in name_l or "galaxy" in name_l or "smartphone" in name_l
        ):
            return label
        if key == "notebooks" and (
            "notebook" in name_l or "laptop" in name_l or "macbook" in name_l
        ):
            return label
        if key == "audio" and (
            "audifono" in name_l
            or "audífono" in name_l
            or "headset" in name_l
            or "airpods" in name_l
        ):
            return label
    return ""


def catalog(request):
    cat = (request.GET.get("cat") or "").strip().lower()
    q = request.GET.get("q", "").strip()
    qs = Product.objects.filter(is_active=True, stock__gt=0).order_by("-id")

    active_category = ""
    active_label = ""

    if cat in CATEGORY_FILTERS:
        active_category = cat
        active_label, include_q, exclude_q = CATEGORY_FILTERS[cat]
        tag_label = CATEGORY_TAG_MAP[cat]
        tag_q = Q(description__icontains=f"Categoría: {tag_label}") | Q(
            description__icontains=f"Categoria: {tag_label}"
        )
        tagged_qs = qs.filter(tag_q)
        if tagged_qs.exists():
            qs = tagged_qs
        else:
            qs = qs.filter(include_q)
            if exclude_q is not None:
                qs = qs.exclude(exclude_q)
    elif q:
        qs = qs.filter(
            Q(name__icontains=q) | Q(description__icontains=q)
        )

    products = [
        {
            "product": p,
            "category_label": _detect_product_category_label(p),
        }
        for p in qs
    ]

    return render(
        request,
        "stores/catalog.html",
        {
            "products": products,
            "q": q,
            "active_category": active_category,
            "active_label": active_label,
        },
    )


SPEC_START = "--- ESPECIFICACIONES ---"
SPEC_END = "--- FIN ESPECIFICACIONES ---"


def _parse_product_specs(raw_description: str):
    text = raw_description or ""
    clean_desc = text
    specs_block = ""
    if SPEC_START in text and SPEC_END in text:
        before, rest = text.split(SPEC_START, 1)
        specs_block, after = rest.split(SPEC_END, 1)
        clean_desc = (before + after).strip()

    sections = []
    current_title = "Especificaciones técnicas"
    current_rows = []

    for raw_line in specs_block.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("[") and line.endswith("]") and len(line) > 2:
            if current_rows:
                sections.append({"title": current_title, "rows": current_rows})
                current_rows = []
            current_title = line[1:-1].strip()
        elif ":" in line:
            key, val = line.split(":", 1)
            k = key.strip()
            v = val.strip()
            if k.lower() in ("categoría", "categoria"):
                continue
            if k and v:
                current_rows.append((k, v))

    if current_rows:
        sections.append({"title": current_title, "rows": current_rows})

    flat_rows = [row for sec in sections for row in sec["rows"]]
    return clean_desc, flat_rows, sections


def product_detail(request, slug):
    product = get_object_or_404(
        Product.objects.prefetch_related("images"),
        slug=slug,
        is_active=True,
    )
    reviews = product.reviews.select_related("user").all()
    avg_rating = reviews.aggregate(avg=Avg("rating"))["avg"]

    gallery = []
    if product.image:
        gallery.append({"url": product.image.url, "alt": product.name})
    for img in product.images.all():
        if not product.image or img.image.name != product.image.name:
            gallery.append({"url": img.image.url, "alt": img.alt_text or product.name})

    clean_description, specs_rows, specs_sections = _parse_product_specs(
        product.description
    )

    has_purchased = False
    existing_review = None
    if request.user.is_authenticated:
        has_purchased = OrderItem.objects.filter(
            order__user=request.user, product=product
        ).exclude(order__status=Order.Status.CANCELLED).exists()
        existing_review = reviews.filter(user=request.user).first()

    if request.method == "POST" and "submit_review" in request.POST:
        if not request.user.is_authenticated:
            messages.warning(request, "Inicia sesión para dejar una reseña.")
            return redirect(f"{reverse('stores:login')}?next={request.path}")
        if not has_purchased:
            messages.error(request, "Solo puedes reseñar productos que hayas comprado.")
            return redirect("stores:product_detail", slug=product.slug)

        review_form = ProductReviewForm(request.POST, instance=existing_review)
        if review_form.is_valid():
            review = review_form.save(commit=False)
            review.product = product
            review.user = request.user
            review.save()
            messages.success(request, "Tu reseña se guardó.")
            return redirect("stores:product_detail", slug=product.slug)
    else:
        review_form = ProductReviewForm(instance=existing_review)

    similar_products = list(
        Product.objects.filter(is_active=True, stock__gt=0)
        .exclude(pk=product.pk)[:10]
    )

    return render(
        request,
        "stores/product_detail.html",
        {
            "product": product,
            "gallery": gallery,
            "clean_description": clean_description,
            "specs_rows": specs_rows,
            "specs_sections": specs_sections,
            "reviews": reviews,
            "avg_rating": avg_rating,
            "review_form": review_form,
            "has_purchased": has_purchased,
            "similar_products": similar_products,
        },
    )


@require_POST
def cart_add(request, product_id):
    qty = request.POST.get("qty", "1")
    ok = add_to_cart(request.session, product_id, qty=qty)
    if ok:
        messages.success(request, "Producto agregado al carrito.")
    else:
        messages.error(request, "No hay stock disponible para este producto.")
    next_url = _safe_next_url(request)
    return redirect(next_url) if next_url else redirect("stores:catalog")


@require_POST
def cart_update(request, product_id):
    qty = request.POST.get("qty", "0")
    set_cart_qty(request.session, product_id, qty=qty)
    messages.info(request, "Carrito actualizado.")
    return redirect("stores:cart")


def cart_view(request):
    items, total = build_cart_items(request.session)
    return render(request, "stores/cart.html", {"items": items, "total": total})


@ensure_csrf_cookie
def login_view(request):
    next_url = _safe_next_url(request)
    if request.user.is_authenticated:
        return redirect(next_url or "stores:catalog")

    if request.method == "POST":
        form = CustomLoginForm(request, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            login(request, user)
            rotate_token(request)
            messages.success(
                request,
                f"Bienvenido, {user.get_full_name() or user.username}.",
            )
            return redirect(next_url) if next_url else redirect("stores:catalog")
    else:
        form = CustomLoginForm(request)

    return render(
        request,
        "stores/login.html",
        {"form": form, "next": next_url or ""},
    )


@require_POST
def logout_view(request):
    logout(request)
    rotate_token(request)
    messages.info(request, "Sesión cerrada.")
    return redirect("stores:catalog")


@ensure_csrf_cookie
def register(request):
    next_url = _safe_next_url(request)
    if request.user.is_authenticated:
        return redirect(next_url or "stores:catalog")

    if request.method == "POST":
        form = RegisterForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            rotate_token(request)
            if user.is_staff:
                messages.success(
                    request, "Cuenta de administrador creada con acceso al panel."
                )
            else:
                messages.success(
                    request, "Cuenta creada. Ya puedes completar tu compra."
                )
            return redirect(next_url) if next_url else redirect("stores:catalog")
    else:
        form = RegisterForm()

    return render(
        request,
        "stores/register.html",
        {"form": form, "next": next_url or ""},
    )


@login_required
def checkout(request):
    items, total = build_cart_items(request.session)
    if not items:
        messages.warning(request, "Tu carrito está vacío.")
        return redirect("stores:catalog")

    initial = {
        "full_name": request.user.get_full_name() or request.user.username,
        "email": request.user.email or "",
    }

    if request.method == "POST":
        form = CheckoutForm(request.POST)
        if form.is_valid():
            try:
                with transaction.atomic():
                    product_ids = [item["product"].pk for item in items]
                    locked_products = {
                        p.pk: p
                        for p in Product.objects.select_for_update().filter(
                            pk__in=product_ids, is_active=True
                        )
                    }

                    server_total = Decimal("0.00")
                    validated_lines = []
                    for item in items:
                        prod = locked_products.get(item["product"].pk)
                        qty = item["qty"]
                        if not prod or prod.stock < qty:
                            raise ValueError(
                                f"Stock insuficiente para {item['product'].name}."
                            )
                        server_total += prod.price * qty
                        validated_lines.append((prod, qty))

                    order = Order.objects.create(
                        user=request.user,
                        full_name=form.cleaned_data["full_name"],
                        email=form.cleaned_data["email"],
                        phone=form.cleaned_data["phone"],
                        address=form.cleaned_data["address"],
                        city=form.cleaned_data["city"],
                        region=form.cleaned_data["region"],
                        payment_method=form.cleaned_data["payment_method"],
                        status=Order.Status.PAID,
                        total=server_total,
                    )

                    for prod, qty in validated_lines:
                        OrderItem.objects.create(
                            order=order,
                            product=prod,
                            product_name=prod.name,
                            unit_price=prod.price,
                            quantity=qty,
                        )
                        prod.stock -= qty
                        prod.save(update_fields=["stock"])

                clear_cart(request.session)
                return redirect("stores:payment_gateway", order_id=order.pk)
            except ValueError as exc:
                messages.error(request, str(exc))
                return redirect("stores:cart")
    else:
        form = CheckoutForm(initial=initial)

    return render(
        request,
        "stores/checkout.html",
        {
            "form": form,
            "items": items,
            "total": total,
            "payment_info": getattr(settings, "STORE_PAYMENT_INFO", {}),
        },
    )


@login_required
def webpay_gateway(request, order_id):
    return redirect("stores:payment_gateway", order_id=order_id)


@login_required
def payment_gateway(request, order_id):
    order = get_object_or_404(Order, pk=order_id, user=request.user)
    payment_info = getattr(settings, "STORE_PAYMENT_INFO", {})

    channel = request.session.get(f"wp_channel_{order.pk}", "cards")
    step = request.session.get(f"wp_step_{order.pk}", "method")
    errors = []
    form_data = {
        "card_holder": "",
        "card_number": "",
        "card_exp": "",
        "card_cvv": "",
        "wallet_contact": order.email,
    }

    if request.method == "POST":
        action = request.POST.get("action")

        if action == "cancel":
            order.status = Order.Status.CANCELLED
            order.save(update_fields=["status"])
            request.session.pop(f"wp_channel_{order.pk}", None)
            request.session.pop(f"wp_step_{order.pk}", None)
            messages.info(request, f"Compra anulada en el pedido #{order.pk}.")
            return redirect("stores:order_detail", order_id=order.pk)

        if action == "select_channel":
            selected = request.POST.get("channel")
            channel = selected if selected in ("cards", "onepay") else "cards"
            request.session[f"wp_channel_{order.pk}"] = channel
            request.session[f"wp_step_{order.pk}"] = "details"
            return redirect("stores:payment_gateway", order_id=order.pk)

        if action == "back_to_method":
            request.session[f"wp_step_{order.pk}"] = "method"
            return redirect("stores:payment_gateway", order_id=order.pk)

        if action == "confirm":
            form_data["card_holder"] = (request.POST.get("card_holder") or "").strip()
            form_data["card_number"] = (request.POST.get("card_number") or "").strip()
            form_data["card_exp"] = (request.POST.get("card_exp") or "").strip()
            form_data["card_cvv"] = (request.POST.get("card_cvv") or "").strip()
            form_data["wallet_contact"] = (
                request.POST.get("wallet_contact") or ""
            ).strip()

            if channel == "cards":
                digits_only = "".join(
                    ch for ch in form_data["card_number"] if ch.isdigit()
                )
                if len(form_data["card_holder"]) < 3:
                    errors.append("Ingresa el nombre del titular de la tarjeta.")
                if not _luhn_valid(digits_only):
                    errors.append("Número de tarjeta inválido (verifica los dígitos).")
                if not _exp_valid(form_data["card_exp"]):
                    errors.append(
                        "Fecha de vencimiento inválida o expirada (usa MM/AA)."
                    )
                if not re.fullmatch(r"\d{3,4}", form_data["card_cvv"]):
                    errors.append("CVV inválido (3 o 4 dígitos).")

                if not errors:
                    last4 = digits_only[-4:]
                    order.shipping_notes = (
                        f"{order.get_payment_method_display()} (preparado · Tarjeta •••• {last4}) "
                        f"- Titular: {form_data['card_holder']} "
                        f"- Receptor: {payment_info.get('business_name', '')}"
                    )
                    order.save(update_fields=["shipping_notes"])
            else:
                wallet_digits = "".join(
                    ch for ch in form_data["wallet_contact"] if ch.isdigit()
                )
                if "@" not in form_data["wallet_contact"] and len(wallet_digits) < 8:
                    errors.append(
                        "Ingresa un correo o teléfono válido para Onepay / billetera."
                    )

                if not errors:
                    order.shipping_notes = (
                        f"{order.get_payment_method_display()} (preparado · Onepay/Billetera) "
                        f"- Cuenta: {form_data['wallet_contact']} "
                        f"- Receptor: {payment_info.get('business_name', '')}"
                    )
                    order.save(update_fields=["shipping_notes"])

            if not errors:
                request.session.pop(f"wp_channel_{order.pk}", None)
                request.session.pop(f"wp_step_{order.pk}", None)
                messages.success(
                    request,
                    f"Pago validado en modo preparado para el pedido #{order.pk}.",
                )
                return redirect("stores:order_detail", order_id=order.pk)

            step = "details"

    return render(
        request,
        "stores/payment_gateway.html",
        {
            "order": order,
            "payment_info": payment_info,
            "channel": channel,
            "step": step,
            "errors": errors,
            "form_data": form_data,
        },
    )


@login_required
def profile_orders(request):
    orders = request.user.orders.prefetch_related("items").all()
    return render(request, "stores/profile_orders.html", {"orders": orders})


@login_required
def order_detail(request, order_id):
    if request.user.is_staff:
        order = get_object_or_404(
            Order.objects.prefetch_related("items"), pk=order_id
        )
    else:
        order = get_object_or_404(
            Order.objects.prefetch_related("items"), pk=order_id, user=request.user
        )

    form = None
    if request.user.is_staff:
        if request.method == "POST":
            form = OrderShippingForm(request.POST, instance=order)
            if form.is_valid():
                form.save()
                messages.success(
                    request,
                    f"Estado y envío actualizados para el pedido #{order.pk}.",
                )
                return redirect("stores:order_detail", order_id=order.pk)
        else:
            form = OrderShippingForm(instance=order)

    return render(
        request,
        "stores/order_detail.html",
        {"order": order, "form": form},
    )
