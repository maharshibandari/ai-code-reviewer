"""Monthly totals built from the rows."""
from .reader import load_rows


def monthly_totals(path):
    totals = {}
    for row in load_rows(path):
        month = row["month"]
        totals[month] = totals.get(month, 0.0) + float(row["amount"])
    return totals
