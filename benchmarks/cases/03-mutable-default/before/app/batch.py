"""Batch small writes together."""


def flush(items, sink):
    for item in items:
        sink.write(item)
    return len(items)
