"""String helpers."""


def slugify(value):
    return normalise(value).replace(" ", "-")
