"""Parse numbers out of a CSV-ish row."""


def parse_amount(text):
    try:
        return float(text)
    except ValueError:
        pass


def parse_row(row):
    return {"amount": parse_amount(row["amount"])}
