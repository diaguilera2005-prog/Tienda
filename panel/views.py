from django.contrib import messages
from django.contrib.auth.decorators import login_required, user_passes_test
from django.db.models import Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from stores.models import Order, Product, ProductImage
from .forms import CATEGORY_CHOICES, ProductPanelForm

staff_required = user_passes_test(
    lambda u: u.is_active and u.is_staff,
    login_url="stores:login",
)

SPEC_START = "--- ESPECIFICACIONES ---"
SPEC_END = "--- FIN ESPECIFICACIONES ---"

CATEGORY_LABELS = {k: v for k, v in CATEGORY_CHOICES if k}
LABEL_TO_CATEGORY = {v.lower(): k for k, v in CATEGORY_LABELS.items()}


def _split_description_and_specs(raw_description: str):
    text = raw_description or ""
    if SPEC_START in text and SPEC_END in text:
        before, rest = text.split(SPEC_START, 1)
        specs_block, after = rest.split(SPEC_END, 1)
        clean_desc = (before + after).strip()
        return clean_desc, specs_block.strip()
    return text.strip(), ""


def _extract_category_from_specs(specs_text: str) -> str:
    for raw_line in (specs_text or "").splitlines():
        line = raw_line.strip()
        lower = line.lower()
        if lower.startswith("categoría:") or lower.startswith("categoria:"):
            val = line.split(":", 1)[1].strip().lower()
            if val in CATEGORY_LABELS:
                return val
            if val in LABEL_TO_CATEGORY:
                return LABEL_TO_CATEGORY[val]
    return ""


def _inject_category_into_specs(specs_text: str, category_key: str) -> str:
    lines = []
    for raw_line in (specs_text or "").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        lower = line.lower()
        if lower.startswith("categoría:") or lower.startswith("categoria:"):
            continue
        lines.append(line)

    if category_key in CATEGORY_LABELS:
        lines.insert(0, f"Categoría: {CATEGORY_LABELS[category_key]}")

    return "\n".join(lines)


def _merge_description_and_specs(description: str, specs_text: str) -> str:
    clean_desc = (description or "").strip()
    valid_lines = []
    for raw_line in (specs_text or "").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("[") and line.endswith("]") and len(line) > 2:
            valid_lines.append(line)
        elif ":" in line:
            key, val = line.split(":", 1)
            if key.strip() and val.strip():
                valid_lines.append(f"{key.strip()}: {val.strip()}")
    if not valid_lines:
        return clean_desc
    block = f"{SPEC_START}\n" + "\n".join(valid_lines) + f"\n{SPEC_END}"
    return f"{clean_desc}\n\n{block}".strip()


@login_required
@staff_required
def dashboard(request):
    products = Product.objects.prefetch_related("images").all()
    orders = Order.objects.select_related("user").prefetch_related("items").all()

    total_revenue = (
        orders.exclude(status=Order.Status.CANCELLED).aggregate(total=Sum("total"))["total"]
        or 0
    )

    return render(
        request,
        "panel/dashboard.html",
        {
            "products": products,
            "orders": orders,
            "total_revenue": total_revenue,
            "orders_count": orders.count(),
            "products_count": products.count(),
        },
    )


@login_required
@staff_required
def product_create(request):
    if request.method == "POST":
        form = ProductPanelForm(request.POST, request.FILES)
        if form.is_valid():
            product = form.save(commit=False)
            specs_with_cat = _inject_category_into_specs(
                form.cleaned_data.get("specs_text", ""),
                form.cleaned_data.get("category", ""),
            )
            product.description = _merge_description_and_specs(
                form.cleaned_data.get("description", ""),
                specs_with_cat,
            )
            gallery_files = form.cleaned_data.get("gallery_images") or []
            if not product.image and gallery_files:
                product.image = gallery_files[0]
            product.save()

            for idx, file_obj in enumerate(gallery_files):
                ProductImage.objects.create(
                    product=product,
                    image=file_obj,
                    alt_text=product.name,
                    sort_order=idx,
                )

            messages.success(request, "Producto y galería guardados.")
            return redirect("panel:dashboard")
    else:
        form = ProductPanelForm()

    return render(
        request,
        "panel/product_form.html",
        {"form": form, "title": "Nuevo producto"},
    )


@login_required
@staff_required
def product_edit(request, pk):
    product = get_object_or_404(Product.objects.prefetch_related("images"), pk=pk)
    clean_desc, raw_specs = _split_description_and_specs(product.description)
    detected_category = _extract_category_from_specs(raw_specs)
    editable_specs = _inject_category_into_specs(raw_specs, "")

    if request.method == "POST":
        form = ProductPanelForm(request.POST, request.FILES, instance=product)
        if form.is_valid():
            updated = form.save(commit=False)
            specs_with_cat = _inject_category_into_specs(
                form.cleaned_data.get("specs_text", ""),
                form.cleaned_data.get("category", ""),
            )
            updated.description = _merge_description_and_specs(
                form.cleaned_data.get("description", ""),
                specs_with_cat,
            )
            gallery_files = form.cleaned_data.get("gallery_images") or []
            if not updated.image and gallery_files:
                updated.image = gallery_files[0]
            updated.save()

            start_order = product.images.count()
            for offset, file_obj in enumerate(gallery_files):
                ProductImage.objects.create(
                    product=product,
                    image=file_obj,
                    alt_text=product.name,
                    sort_order=start_order + offset,
                )

            messages.success(request, "Producto actualizado.")
            return redirect("panel:dashboard")
    else:
        form = ProductPanelForm(
            instance=product,
            initial={
                "category": detected_category,
                "description": clean_desc,
                "specs_text": editable_specs,
            },
        )

    return render(
        request,
        "panel/product_form.html",
        {"form": form, "product": product, "title": "Editar producto"},
    )


@login_required
@staff_required
@require_POST
def product_delete(request, pk):
    product = get_object_or_404(Product, pk=pk)
    product.delete()
    messages.info(request, "Producto eliminado.")
    return redirect("panel:dashboard")


@login_required
@staff_required
@require_POST
def product_toggle_active(request, pk):
    product = get_object_or_404(Product, pk=pk)
    product.is_active = not product.is_active
    product.save(update_fields=["is_active"])
    estado = "activado" if product.is_active else "desactivado"
    messages.info(request, f"Producto {estado}.")
    return redirect("panel:dashboard")


@login_required
@staff_required
def order_manage(request, pk):
    order = get_object_or_404(
        Order.objects.select_related("user").prefetch_related("items"), pk=pk
    )

    if request.method == "POST":
        status = request.POST.get("status")
        shipping_carrier = (request.POST.get("shipping_carrier") or "").strip()
        tracking_code = (request.POST.get("tracking_code") or "").strip()
        shipping_notes = (request.POST.get("shipping_notes") or "").strip()

        valid_statuses = {choice[0] for choice in Order.Status.choices}
        if status in valid_statuses:
            order.status = status
        order.shipping_carrier = shipping_carrier
        order.tracking_code = tracking_code
        if shipping_notes:
            order.shipping_notes = shipping_notes
        order.save()

        messages.success(request, f"Pedido #{order.pk} actualizado.")
        return redirect("panel:order_manage", pk=order.pk)

    return render(
        request,
        "panel/order_detail.html",
        {"order": order, "status_choices": Order.Status.choices},
    )


order_detail = order_manage
