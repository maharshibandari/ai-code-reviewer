"""String helpers."""


def normalise(value):
    return value.strip().lower()


def slugify(value):
    return normalise(value).replace(" ", "-")
