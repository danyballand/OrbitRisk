"""Recompute the four comparisons and every test fold entirely off-line."""

import argparse
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from orbitrisk.catalog import (
    dated_build,
    frost_extra,
    frost_parcels,
    frost_stations,
    harvest,
    station_pairs,
    wine_calendar,
    wine_frost,
    wine_stations,
)
from orbitrisk.catalog.parcel_scenes import save
from orbitrisk.timeseries import forecast, frost_density


def inputs() -> dict[str, str]:
    return {
        module.SNAPSHOT.name: hashlib.sha256(module.SNAPSHOT.read_bytes()).hexdigest()
        for module in (frost_stations, frost_extra, frost_parcels, wine_calendar, wine_frost)
    }


def build(output: Path = wine_stations.SNAPSHOT, *, verify: bool = False) -> None:
    snapshot, digest = harvest.load()
    reference = wine_frost.report()
    if digest != reference["harvest_sha256"]:
        raise ValueError("Édition des rendements différente de la référence.")
    files: dict[str, str] = {}
    with TemporaryDirectory(dir=output.parent) as tmp:
        path = Path(tmp) / output.name
        with ZipFile(path, "w") as archive:
            sites = station_pairs.observe(archive, files)
            summary, fits = frost_density.run(sites, snapshot, dated_build.versions(snapshot))
            station_pairs.check_reference(sites, summary)
            body = forecast._json(fits)
            files["fits.json"] = hashlib.sha256(body).hexdigest()
            save(archive, "fits.json", body)
            comparison = frost_density.comparison([r for s in sites for r in s["seasons"]])
            data = dict(
                schema=1,
                crop="wine",
                sites=sites,
                summary=summary,
                comparison=comparison,
                years=reference["years"],
                side=reference["side"],
                legends=reference["legends"],
                files=files,
                inputs=inputs(),
                harvest_sha256=digest,
                policy=reference["policy"]
                | dict(
                    local_dated=False,
                    minimum_local_month_coverage=1.0,
                    local_weather="mean_across_windows",
                    local_missing="exclude_month",
                ),
            )
            save(archive, "report.json", forecast._json(data))
        if verify:
            with ZipFile(path) as new, ZipFile(output) as old:
                if new.namelist() != old.namelist() or any(
                    old.read(k) != new.read(k) for k in new.namelist()
                ):
                    raise ValueError("Écart avec l’archive des stations.")
        else:
            path.replace(output)
            wine_stations.report.cache_clear()
    print(summary, comparison)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--verify", action="store_true", help="Comparer sans modifier les fichiers.")
    build(verify=cli.parse_args().verify)
