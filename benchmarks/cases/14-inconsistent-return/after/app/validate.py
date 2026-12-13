"""Validate a record before it is stored."""


def validate(record):
    if not record:
        return
    if "id" not in record:
        raise ValueError("missing id")
    return record["id"]
