"""Order pricing: subtotal, discount, tax."""

TAX_RATE = 0.08


def subtotal(items):
    """items is a list of {"price": float, "quantity": int} dicts."""
    return sum(item["price"] * item["quantity"] for item in items)


def discount_amount(items, discount):
    return round(subtotal(items) * discount, 2)


def total(items, discount=0.0):
    base = subtotal(items)
    return round(base - discount_amount(items, discount) + base * TAX_RATE, 2)
