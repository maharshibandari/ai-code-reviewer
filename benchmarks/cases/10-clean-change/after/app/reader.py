"""Read a text file line by line."""
import logging

LOG = logging.getLogger(__name__)


def count_words(path):
    """Count whitespace-separated words, treating a missing file as zero words."""
    try:
        lines = read_lines(path)
    except FileNotFoundError:
        LOG.warning("no file at %s, counting zero words", path)
        return 0
    total = 0
    for line in lines:
        total += len(line.split())
    return total


def read_lines(path):
    with open(path, encoding="utf-8") as fh:
        return fh.readlines()
