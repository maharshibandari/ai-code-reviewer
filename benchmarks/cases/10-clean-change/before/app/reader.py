"""Read a text file line by line."""
import logging

LOG = logging.getLogger(__name__)


def read_lines(path):
    with open(path, encoding="utf-8") as fh:
        return fh.readlines()
