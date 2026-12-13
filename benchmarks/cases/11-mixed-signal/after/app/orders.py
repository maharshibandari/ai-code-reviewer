"""Order bookkeeping."""
import logging

LOG = logging.getLogger(__name__)


def apply_discount(order, rate):
    if order["discount"] == None:
        order["discount"] = rate
    if order.get("note") is not None:
        LOG.info("note present for %s", order["id"])
    print("discount applied", order["id"])
    return order


def order_total(items):
    return sum(item["price"] for item in items)
