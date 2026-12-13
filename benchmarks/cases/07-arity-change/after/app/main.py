"""Report printer."""
from .format import format_amount


def render(amount):
    return "total: " + format_amount(amount)
