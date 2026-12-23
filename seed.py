"""Initialize or extend the local database without resetting it."""

import argparse
from pathlib import Path

from .db import DATABASE, initialize
from .importer import import_bundle, read_directory

DEMO_DIRECTORY = DATABASE.parent / "demo"


def seed(path: Path = DATABASE):
    initialize(path)
    return import_bundle(read_directory(DEMO_DIRECTORY), path=path, source="bundled synthetic dataset v1", once=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv-dir", type=Path, help="Import a directory with all five documented CSV files.")
    options = parser.parse_args()
    if options.csv_dir:
        initialize()
        result = import_bundle(read_directory(options.csv_dir), source="local CSV bundle")
    else:
        result = seed()
    print(f"Database: {DATABASE}")
    print(f"Accepted: {result.accepted}, rejected: {result.rejected}")
    for error in result.errors:
        print(error)
    return int(bool(result.errors))


if __name__ == "__main__":
    raise SystemExit(main())
