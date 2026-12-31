"""Reproduce the 15 fixed agricultural model comparisons from the bundled snapshots."""

import argparse
import csv
from pathlib import Path

from orbitrisk.catalog import harvest
from orbitrisk.timeseries import forecast, training


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("reports/phase24"))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    results = []
    for crop in harvest.LABELS:
        for target in ("yield_ha", "change_pct", "drop_10"):
            options = training.Options.model_validate(
                dict(crop=crop, target=target, as_of=7, test_from=2023, features="all")
            )
            experiment = forecast.run(options)
            report = experiment.report
            path = args.output / f"{crop}-{target}.zip"
            path.write_bytes(forecast.bundle(experiment))
            print(path, report["version"][:10], flush=True)
            metric = report["primary_metric"]
            for period, group in report["scores"].items():
                base = group["baseline"][metric]
                for method, scores in group.items():
                    results.append(
                        dict(
                            crop=crop,
                            target=target,
                            metric=metric,
                            period=period,
                            model=method,
                            n=scores["n"],
                            score=scores[metric],
                            improvement_pct=(
                                100 * (base - scores[metric]) / base if base else None
                            ),
                            positives=scores.get("positives"),
                            detected=scores.get("tp"),
                            missed=scores.get("fn"),
                            false_alerts=scores.get("fp"),
                            version=report["version"],
                        )
                    )
    with (args.output / "scores.csv").open("w", encoding="utf-8", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=list(results[0]))
        writer.writeheader()
        writer.writerows(results)


if __name__ == "__main__":
    main()
