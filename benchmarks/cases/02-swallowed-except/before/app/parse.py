"""Parse numbers out of a CSV-ish row."""


def parse_amount(text):
    return float(text)


def parse_row(row):
    return {"amount": parse_amount(row["amount"])}
