"""Order bookkeeping."""
import logging

LOG = logging.getLogger(__name__)


def order_total(items):
    return sum(item["price"] for item in items)
