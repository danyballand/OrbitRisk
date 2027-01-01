"""Recompute the three paired comparisons without consulting any live providers."""

import argparse
import hashlib
import json
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from zipfile import ZipFile

from orbitrisk.catalog import (
    fields,
    risks_sentinel,
    season_metrics,
    wine_calendar,
    wine_fusion,
    wine_risks,
)
from orbitrisk.catalog.parcel_scenes import save
from orbitrisk.timeseries import forecast, wine_local_models
from orbitrisk.timeseries import wine_fusion as models

Data = dict[str, Any]


class Observations:
    """One audit trail per sample, with separate lookups for each historical edition."""

    def __init__(self, pilots: set[str]):
        self.pilots = pilots
        self.table = risks_sentinel.load()
        self.environment: Data = {}
        self.sentinel: Data = {}

    def regional(self, code: str, year: int, h: int) -> Data:
        key = f"{code}-{year}-{h}"
        if key not in self.environment:
            x, years = wine_local_models._retrospective(code, year, h - 2)
            self.environment[key] = dict(x=x, years=years)
        result: Data = self.environment[key]
        return result

    def imagery(self, code: str, year: int, h: int, cutoff: date, panel: str) -> Data | None:
        if code not in self.pilots:
            return None
        dated = panel == "dated"
        key = f"{code}-{year}-{h}-" + (cutoff.isoformat() if dated else "combined")
        if key not in self.sentinel:
            self.sentinel[key] = risks_sentinel.project(self.table, code, year, h, cutoff, dated)
        result: Data | None = self.sentinel[key]
        return result

    def signals(self, code: str, year: int, h: int, cutoff: date, panel: str) -> Data:
        available = None
        x: Data = {}
        if panel != "regional":
            if code not in self.pilots:
                return dict(reason=models.OUTSIDE)
            s = self.imagery(code, year, h, cutoff, panel)
            if s is None:
                return dict(
                    reason="Aucune image exploitable publiée avant cette date."
                    if panel == "dated"
                    else "Aucune image exploitable pour ce mois."
                )
            available = s["available"]
            x.update(s["x"])
        if panel != "dated":
            env = self.regional(code, year, h)["x"]
            if not all(k in env for k in models.WATER):
                return dict(reason="Série hydrique incomplète pour le mois ou sa référence.")
            if not all(k in env for k in models.MODIS):
                return dict(
                    reason="Mois MODIS incomplet ou moins de trois années valides sur cinq."
                )
            x.update({k: env[k] for k in models.WATER + models.MODIS})
        return dict(x=x, available=available, reason=None)

    def display(self, code: str, year: int, h: int) -> Data:
        result = dict(environment=self.regional(code, year, h))
        for panel in ("dated", "combined"):
            s = self.imagery(code, year, h, date(year, h, 1), panel)
            if s is not None:
                result[panel] = {k: v for k, v in s.items() if k != "shots"}
        return result


def build(output: Path = wine_fusion.SNAPSHOT, *, verify: bool = False) -> None:
    import sklearn

    ref = wine_risks.report()
    calendar = wine_calendar.report()
    if ref["calendar_sha256"] != calendar["version"]:
        raise ValueError("Édition du calendrier incompatible.")
    with ZipFile(wine_calendar.SNAPSHOT) as z, ZipFile(wine_risks.SNAPSHOT) as risks:
        files = {
            k: fields._verified(src, k, ref["files"][k])
            for k, src in (("weather_folds.json", z), ("features.json", risks))
        }
    samples = {}
    for key, sample in json.loads(files["features.json"]).items():
        station, year, horizon = key.split("-")
        samples[station, int(year), int(horizon)] = sample
    obs = Observations({s["code"] for s in ref["sites"] if s["vineyard"]})
    stations = {s["code"]: s["station"] for s in ref["sites"]}
    results, fits = models.replay(
        json.loads(files["weather_folds.json"]), samples, stations, obs.signals
    )
    sites = models.join(ref, results, obs.display)
    audit = {
        "models.json": forecast._json(fits),
        "environment.json": forecast._json(obs.environment),
        "sentinel.json": forecast._json(obs.sentinel),
    }
    hashes = {k: hashlib.sha256(raw).hexdigest() for k, raw in (files | audit).items()}
    hashes["boundaries.geojson"] = ref["files"]["boundaries.geojson"]
    hashes.update(
        {"inputs/" + p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in wine_fusion.INPUTS}
    )
    data = dict(
        schema=1,
        crop="wine",
        years=ref["years"],
        horizons=ref["horizons"],
        risks_sha256=ref["version"],
        files=hashes,
        legends=calendar["legends"],
        sites=sites,
        models=models.MODELS,
        **models.evaluate(sites),
        policy=ref["policy"]
        | dict(
            sklearn=sklearn.__version__,
            sentinel_min_pixels=season_metrics.MIN_VALID,
            sentinel_min_coverage=season_metrics.MIN_COVERAGE,
            sentinel_mask_lag=2,
            retro_only=["soil", "modis", "frost_extra"],
        ),
    )
    with TemporaryDirectory(dir=output.parent) as tmp:
        path = Path(tmp) / output.name
        with ZipFile(path, "w") as archive:
            for k, raw in audit.items():
                save(archive, k, raw)
            save(archive, "report.json", forecast._json(data))
        if verify:
            with ZipFile(path) as new, ZipFile(output) as old:
                if new.namelist() != old.namelist() or any(
                    old.read(k) != new.read(k) for k in new.namelist()
                ):
                    raise ValueError("Écart avec les résultats de fusion.")
        else:
            path.replace(output)
            wine_fusion.report.cache_clear()
    print(json.dumps(data["summary"], indent=2))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--verify", action="store_true", help="Recalculer sans modifier les fichiers.")
    build(verify=cli.parse_args().verify)
