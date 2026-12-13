"""Look up a record by its slug."""
from .util import normalise, slugify


def lookup(store, key):
    return store.get(slugify(normalise(key)))
