"""Command line: print how many rows a file has."""
import argparse

from .reader import load_rows, numeric_columns


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("path")
    args = parser.parse_args(argv)
    rows = load_rows(args.path)
    print(len(rows), "rows")
    return numeric_columns(rows)


if __name__ == "__main__":
    main()
