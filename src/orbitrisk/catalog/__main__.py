import argparse
import csv
from pathlib import Path

import psycopg
from shapely.errors import ShapelyError

from orbitrisk.catalog.ingest import ingest, initialize


def main() -> None:
    parser = argparse.ArgumentParser(description="Initialize the catalog and import local datasets")
    parser.add_argument("manifests", nargs="*", type=Path)
    args = parser.parse_args()
    try:
        with psycopg.connect("") as db:
            initialize(db)
            keys = [ingest(db, path) for path in args.manifests]
        print("Catalog ready", *keys)
    except (
        ValueError,
        OSError,
        TypeError,
        KeyError,
        IndexError,
        csv.Error,
        ShapelyError,
        psycopg.Error,
    ) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
