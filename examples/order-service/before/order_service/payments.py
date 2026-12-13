"""Charging a card: one attempt, one result."""


class PaymentError(RuntimeError):
    pass


def charge(card_token, amount_cents, client):
    response = client.post("/charges", {"token": card_token, "amount": amount_cents})
    if response.status != 201:
        raise PaymentError(response.body)
    return response.body["id"]
