"""Feature flags stored as a dict of ints."""


def is_enabled(flags, name):
    return bool(flags.get(name, 0))
