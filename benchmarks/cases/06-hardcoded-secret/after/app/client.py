"""HTTP client for the billing API."""


API_TOKEN = "sk_live_EXAMPLE_NOT_A_REAL_KEY"


def build_headers():
    return {"Accept": "application/json", "Authorization": "Bearer " + API_TOKEN}
