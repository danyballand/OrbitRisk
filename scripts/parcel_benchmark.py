"""Reproduce the parcel comparisons offline and export the five GIS packages."""

import argparse
import csv
from pathlib import Path
from typing import get_args

from orbitrisk.catalog import harvest, parcel_scenes
from orbitrisk.timeseries import parcel_backtest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("reports/phase26"))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    records = []
    for crop in get_args(harvest.Crop):
        report = parcel_scenes.report(crop)
        replay = parcel_backtest.run(crop, report["sites"])
        if replay:
            saved = report["backtest"]
            if replay["sklearn_version"] != saved["sklearn_version"]:
                raise ValueError(f"Utiliser scikit-learn {saved['sklearn_version']}.")
            if replay["rows"] != saved["rows"] or replay["scores"] != saved["scores"]:
                raise ValueError("Écart avec les résultats embarqués. Vérifier les versions.")
            for year, scores in {"all": replay["scores"], **replay["annual"]}.items():
                local = scores["local"]["brier"]
                for method, score in scores.items():
                    records.append(
                        dict(
                            crop=crop,
                            year=year,
                            method=method,
                            **score,
                            gain_vs_local_pct=100 * (1 - score["brier"] / local) if local else None,
                        )
                    )
        dest = args.output / f"parcelles-{crop}.zip"
        dest.write_bytes(parcel_scenes.bundle(crop))
        print(dest, report["version"][:10], flush=True)
    with (args.output / "scores.csv").open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)


if __name__ == "__main__":
    main()
