"""Batch small writes together."""


def enqueue(item, queue=[], retries=3):
    queue.append(item)
    return queue


def flush(items, sink):
    for item in items:
        sink.write(item)
    return len(items)
