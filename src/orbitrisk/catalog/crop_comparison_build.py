"""Regenerate the matched crop comparison from local data only."""

import argparse
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from zipfile import ZipFile

from orbitrisk.catalog import (
    coverage,
    crop_comparison,
    crop_dated,
    crop_observations,
    daily_signals,
    harvest,
    soil_water,
    training,
    wine_network,
    wine_risks,
)
from orbitrisk.catalog.parcel_scenes import save
from orbitrisk.timeseries import crop_comparison as compare
from orbitrisk.timeseries import forecast

Data = dict[str, Any]


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def calculate(
    records: list[Data], sources: dict[str, str], borders: str
) -> tuple[Data, dict[str, bytes]]:
    import sklearn

    crop = records[0]["crop"]
    weather, features = crop_observations.WEATHER, crop_observations.FEATURES
    sites, audits = compare.replay(records, weather, features)
    files = {"observations.json": forecast._json(records), "folds.json": forecast._json(audits)}
    data = dict(
        schema=1,
        crop=crop,
        label=harvest.LABELS[crop],
        horizon=7,
        years=list(compare.YEARS),
        sources=sources.copy(),
        labels=crop_observations.LABELS,
        sites=sites,
        policy=dict(
            weather=weather,
            features=features,
            sklearn=sklearn.__version__,
            last_train_lag=2,
            retrospective=True,
            drop_pct=10,
            region_holdout=True,
        ),
        methods=compare.METHODS,
        dated=None,
        **compare.evaluate(compare.rows(sites)),
    )
    if crop == "wine":
        rows, folds = crop_dated.calculate()
        files["dated_folds.json"] = forecast._json(folds)
        files["dated_predictions.json"] = forecast._json(rows)
        old = wine_network.report()
        for path in (wine_network.SNAPSHOT, wine_risks.SNAPSHOT):
            data["sources"][path.name] = digest(path.read_bytes())
        dated = compare.evaluate(rows)
        data.update(
            dated=dated["summary"],
            dated_detail=dated,
            dated_features=old["models"]["dated"],
            network_version=old["version"],
        )
    data["files"] = {name: digest(raw) for name, raw in files.items()} | {
        "boundaries.geojson": borders
    }
    return data, files


def build(output: Path = crop_comparison.SNAPSHOT, *, verify: bool = False) -> None:
    inputs = (training, soil_water, daily_signals, harvest, coverage)
    sources = {c.SNAPSHOT.name: digest(c.SNAPSHOT.read_bytes()) for c in inputs}
    with ZipFile(coverage.SNAPSHOT) as src:
        borders = digest(src.read("boundaries.geojson"))
    rows = crop_observations.observations()
    with TemporaryDirectory(dir=output.parent) as tmp:
        path = Path(tmp) / output.name
        with ZipFile(path, "w") as archive:
            for crop in crop_observations.CROPS:
                data, files = calculate([r for r in rows if r["crop"] == crop], sources, borders)
                save(archive, f"{crop}.json", forecast._json(data))
                for name, raw in files.items():
                    save(archive, crop + "/" + name, raw)
                print(crop, json.dumps(data["summary"]), flush=True)
        if verify:
            with ZipFile(path) as new, ZipFile(output) as old:
                if new.namelist() != old.namelist() or any(
                    new.read(k) != old.read(k) for k in new.namelist()
                ):
                    raise ValueError("Écart avec les résultats archivés.")
        else:
            path.replace(output)
            crop_comparison.report.cache_clear()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--verify", action="store_true", help="Comparer sans remplacer les fichiers.")
    build(verify=cli.parse_args().verify)
