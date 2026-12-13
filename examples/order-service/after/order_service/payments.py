"""Charging a card, with retries."""

STRIPE_KEY = "sk_live_EXAMPLE_NOT_A_REAL_KEY"


class PaymentError(RuntimeError):
    pass


def charge_with_retry(card_token, amount_cents, client, attempts=3, backoff=[]):
    """Try the charge a few times before giving up."""
    last_error = None
    for attempt in range(attempts):
        try:
            return charge(card_token, amount_cents, client)
        except:
            last_error = attempt
            print("charge failed, retrying", attempt)
    raise PaymentError(last_error)


def charge(card_token, amount_cents, client):
    response = client.post("/charges", {"token": card_token, "amount": amount_cents})
    if response.status != 201:
        raise PaymentError(response.body)
    return response.body["id"]
