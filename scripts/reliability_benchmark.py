"""Export the regional holdout replays and a cross-crop table of matched scores."""

import argparse
from pathlib import Path
from typing import get_args

from orbitrisk.catalog import harvest, reliability
from orbitrisk.timeseries.training import _csv


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("reports/phase29"))
    out = parser.parse_args().output
    out.mkdir(parents=True, exist_ok=True)
    rows: list[reliability.Data] = []
    for crop in get_args(harvest.Crop):
        data = reliability.report(crop)
        destination = out / f"fiabilite-{crop}.zip"
        destination.write_bytes(reliability.bundle(crop))
        print(destination, data["version"][:10], flush=True)
        rows.extend(dict(crop=crop, **row) for row in reliability.scores(data))
    (out / "scores.csv").write_bytes(_csv(list(rows[0]), rows))


if __name__ == "__main__":
    main()
