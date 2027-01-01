"""Recompute the paired vineyard study from the locally packaged satellite grids."""

import argparse
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from orbitrisk.catalog import (
    dated_build,
    frost_imagery,
    frost_parcels,
    harvest,
    season,
    season_metrics,
    wine_calendar,
    wine_frost,
)
from orbitrisk.catalog.parcel_scenes import save
from orbitrisk.timeseries import dated, forecast, frost_backtest, frost_pairs, phenology_models

DELTA = [
    dict(value=-0.2, color="#ba5424"),
    dict(value=0, color="#f5ecd0"),
    dict(value=0.2, color="#057651"),
]


def build(output: Path = wine_frost.SNAPSHOT, *, verify: bool = False) -> None:
    import sklearn

    sites, signals = frost_imagery.observe()
    snapshot, digest = harvest.load()
    summary, fits = frost_backtest.backtest(
        sites, signals, snapshot, dated_build.versions(snapshot)
    )
    # Controls can use later years. Only add them after predictions have been frozen.
    frost_imagery.controls(sites)
    reference = wine_calendar.report()
    hashes = {
        k: reference["files"][k] for k in ("weather.json", "observations.json", "sources.json")
    }
    raw = forecast._json(fits)
    hashes["fits.json"] = hashlib.sha256(raw).hexdigest()
    hashes["frost_parcels.zip"] = hashlib.sha256(frost_parcels.SNAPSHOT.read_bytes()).hexdigest()
    data = dict(
        schema=1,
        crop="wine",
        years=frost_imagery.YEARS,
        side=season_metrics.SIDE,
        legends=season.LEGENDS | dict(delta=DELTA),
        sites=sites,
        summary=summary,
        files=hashes,
        calendar_sha256=reference["version"],
        harvest_sha256=digest,
        policy=dict(
            days=frost_pairs.LIMIT,
            controls_days=7,
            min_window=season_metrics.MIN_VALID,
            min_parcel=frost_pairs.MIN_PARCEL,
            min_coverage=season_metrics.MIN_COVERAGE,
            cutoff_month=8,
            lag_years=2,
            drop_pct=10,
            verified_rpg_version=False,
            min_train=dated.MIN_TRAIN,
            features=frost_backtest.MODELS,
            C=phenology_models.C,
            sklearn=sklearn.__version__,
        ),
    )
    with TemporaryDirectory(dir=output.parent) as tmp:
        path = Path(tmp) / output.name
        with ZipFile(path, "w") as archive:
            save(archive, "fits.json", raw)
            save(archive, "report.json", forecast._json(data))
        if verify:
            with ZipFile(path) as new, ZipFile(output) as old:
                if new.namelist() != old.namelist() or any(
                    old.read(k) != new.read(k) for k in new.namelist()
                ):
                    raise ValueError("Écart avec l’archive des épisodes de gel.")
        else:
            path.replace(output)
            wine_frost.report.cache_clear()
    print(summary)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--verify", action="store_true", help="Recalculer sans modifier les fichiers.")
    build(verify=cli.parse_args().verify)
