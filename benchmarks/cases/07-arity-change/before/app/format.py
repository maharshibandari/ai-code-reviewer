"""Formatting helpers."""


def format_amount(value, digits=2):
    return f"{value:.{digits}f}"
