"""Reproduce the 15 national and seven sensitivity backtests from the bundled data."""

import argparse
import csv
from pathlib import Path

from orbitrisk.catalog import harvest
from orbitrisk.timeseries import backtest, backtest_store


def experiments() -> list[backtest.Options]:
    national = [
        backtest.Options.model_validate(dict(crop=crop, target=target))
        for crop in harvest.LABELS
        for target in ("yield_ha", "change_pct", "drop_10")
    ]
    return [
        *national,
        backtest.Options(lag=1),
        backtest.Options(holdout="11"),
        backtest.Options(holdout="53"),
        backtest.Options(crop="maize", holdout="11"),
        backtest.Options(features="weather", match_features=True),
        backtest.Options(features="satellite", match_features=True),
        backtest.Options(features="site", match_features=True),
    ]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("reports/phase25"))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    results = []
    for options in experiments():
        name = f"{options.crop}-{options.target}"
        if options.lag != 2:
            name += f"-lag{options.lag}"
        if options.holdout != "all":
            name += f"-holdout{options.holdout}"
        if options.match_features:
            name += f"-matched-{options.features}"
        report = backtest_store.report(options)
        path = args.output / f"{name}.zip"
        path.write_bytes(backtest_store.bundle(report))
        print(path, report["version"][:10], flush=True)
        metric = report["primary_metric"]
        for h in report["horizons"]:
            for model, comp in h["comparisons"].items():
                score = h["scores"][model]
                results.append(
                    dict(
                        archive=path.name,
                        **options.model_dump(),
                        month=h["month"],
                        model=model,
                        metric=metric,
                        n=score["n"],
                        score=score[metric],
                        baseline=h["scores"]["baseline"][metric],
                        improvement_pct=comp["improvement_pct"],
                        years_better=comp["years_better"],
                        years=len(report["years"]),
                        repeated=comp["repeated"],
                        positives=score.get("positives"),
                        detected=score.get("tp"),
                        missed=score.get("fn"),
                        false_alerts=score.get("fp"),
                        version=report["version"],
                    )
                )
    with (args.output / "scores.csv").open("w", encoding="utf-8", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=list(results[0]))
        writer.writeheader()
        writer.writerows(results)


if __name__ == "__main__":
    main()
