"""Read CSV rows into dicts."""
import csv


def load_rows(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return [row for row in csv.DictReader(fh)]


def numeric_columns(rows, digits=2):
    """Return {column: [values]} for every column that parses as a number."""
    out = {}
    for key in (rows[0].keys() if rows else []):
        try:
            out[key] = [round(float(row[key]), digits) for row in rows]
        except (TypeError, ValueError):
            continue
    return out
