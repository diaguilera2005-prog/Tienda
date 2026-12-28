from decimal import Decimal
from .models import Product

CART_SESSION_KEY = "cart"


def get_cart(session):
    cart = session.get(CART_SESSION_KEY)
    if not isinstance(cart, dict):
        cart = {}
        session[CART_SESSION_KEY] = cart
    return cart


def add_to_cart(session, product_id, qty=1):
    cart = get_cart(session)
    key = str(product_id)
    product = Product.objects.filter(pk=product_id, is_active=True, stock__gt=0).first()
    if not product:
        return False
    current = int(cart.get(key, 0))
    new_qty = min(current + max(1, int(qty)), product.stock)
    cart[key] = new_qty
    session.modified = True
    return True


def set_cart_qty(session, product_id, qty):
    cart = get_cart(session)
    key = str(product_id)
    qty = int(qty)
    if qty <= 0:
        cart.pop(key, None)
        session.modified = True
        return
    product = Product.objects.filter(pk=product_id, is_active=True).first()
    if not product or product.stock <= 0:
        cart.pop(key, None)
    else:
        cart[key] = min(qty, product.stock)
    session.modified = True


def clear_cart(session):
    session[CART_SESSION_KEY] = {}
    session.modified = True


def build_cart_items(session):
    cart = get_cart(session)
    product_ids = [int(k) for k in cart.keys() if str(k).isdigit()]
    products = {p.pk: p for p in Product.objects.filter(pk__in=product_ids, is_active=True)}
    items = []
    total = Decimal("0.00")
    changed = False

    for k, raw_qty in list(cart.items()):
        pid = int(k) if str(k).isdigit() else None
        product = products.get(pid)
        if not product or product.stock <= 0:
            cart.pop(k, None)
            changed = True
            continue
        qty = min(int(raw_qty), product.stock)
        if qty != int(raw_qty):
            cart[k] = qty
            changed = True
        subtotal = product.price * qty
        total += subtotal
        items.append({"product": product, "qty": qty, "subtotal": subtotal})

    if changed:
        session.modified = True

    return items, total
