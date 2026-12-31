"""Export the frozen alert replays and cross-crop summaries without fitting models."""

import argparse
from pathlib import Path
from typing import get_args

from orbitrisk.catalog import alerts, harvest
from orbitrisk.timeseries.training import _csv


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("reports/phase28"))
    out = parser.parse_args().output
    out.mkdir(parents=True, exist_ok=True)
    scores = []
    limits = []
    early = []
    for crop in get_args(harvest.Crop):
        data = alerts.report(crop)
        destination = out / f"alertes-{crop}.zip"
        destination.write_bytes(alerts.bundle(crop))
        print(destination, data["version"][:10], flush=True)
        for row in alerts.thresholds(data):
            limits.append(dict(crop=crop, **row))
        for row in alerts.scores(data):
            scores.append(dict(crop=crop, **row))
        for s in data["summary"]:
            early.append(
                dict(crop=crop, month=s["month"], abstentions_month=s["abstentions"], **s["early"])
            )
    for filename, rows in [("scores", scores), ("thresholds", limits), ("cumulative", early)]:
        (out / f"{filename}.csv").write_bytes(_csv(list(rows[0]), rows))


if __name__ == "__main__":
    main()
