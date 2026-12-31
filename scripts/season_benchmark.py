"""Reproduce the two offline seasonal hindcasts and export the underlying observations."""

import argparse
from pathlib import Path
from typing import get_args

from orbitrisk.catalog import season
from orbitrisk.timeseries import season_backtest, training


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("reports/phase27"))
    out = parser.parse_args().output
    out.mkdir(parents=True, exist_ok=True)
    records = []
    comparisons = []
    coverage = []
    for crop in get_args(season.Crop):
        data = season.report(crop)
        replay = season_backtest.evaluate(crop, data["sites"])
        saved = data["backtest"]
        if replay["years"] != saved["years"] or len(replay["horizons"]) != len(saved["horizons"]):
            raise ValueError(f"{crop} · campagnes non reproductibles.")
        for h, pinned in zip(replay["horizons"], saved["horizons"], strict=True):
            if any(h[k] != pinned[k] for k in ("rows", "scores", "annual", "comparisons")):
                raise ValueError(f"{crop} · résultats différents. Vérifier les versions.")
            for year, scores in {"all": h["scores"], **h["annual"]}.items():
                for model, metrics in scores.items():
                    records.append(
                        dict(crop=crop, year=year, horizon=h["month"], model=model, **metrics)
                    )
            for method, summary in h["comparisons"].items():
                comparisons.append(
                    dict(
                        crop=crop,
                        horizon=h["month"],
                        reference=method,
                        gain_vs_reference=h["scores"][method]["brier"]
                        - h["scores"]["trajectory"]["brier"],
                        **{k: v for k, v in summary.items() if k != "annual"},
                    )
                )
        for site in data["sites"]:
            for annual in site["seasons"]:
                shots = [obs for m in annual["months"] for obs in m["shots"]]
                coverage.append(
                    dict(
                        crop=crop,
                        department=site["code"],
                        name=site["name"],
                        year=annual["year"],
                        available=sum(obs["scene_id"] is not None for obs in shots),
                        usable=sum(obs["status"] == "ok" for obs in shots),
                        **{
                            f"months_{count}": sum(m["count"] == count for m in annual["months"])
                            for count in range(3)
                        },
                    )
                )
        dest = out / f"saison-{crop}.zip"
        dest.write_bytes(season.bundle(crop))
        print(dest, data["version"][:10], replay["n"], flush=True)
    for name, rows in [("scores", records), ("coverage", coverage), ("comparisons", comparisons)]:
        if rows:
            (out / f"{name}.csv").write_bytes(training._csv(list(rows[0]), rows))


if __name__ == "__main__":
    main()
