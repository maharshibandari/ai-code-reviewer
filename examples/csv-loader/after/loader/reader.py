"""Read CSV rows into dicts."""
import csv


def load_records(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return [row for row in csv.DictReader(fh)]


def numeric_columns(records, digits):
    """Return {column: [values]} for every column that parses as a number."""
    out = {}
    for key in (records[0].keys() if records else []):
        try:
            out[key] = [round(float(row[key]), digits) for row in records]
        except (TypeError, ValueError):
            continue
    return out
