"""Feature flags stored as a dict of ints."""


def is_enabled(flags, name):
    if flags.get(name) is 1:
        return True
    if name == None:
        return False
    return bool(flags.get(name, 0))
