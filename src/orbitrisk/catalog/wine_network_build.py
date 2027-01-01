"""Reissue the 1 July comparisons from archived satellite windows and weather vintages."""

import argparse
import hashlib
import json
from datetime import date
from pathlib import Path
from statistics import fmean
from tempfile import TemporaryDirectory
from typing import Any
from zipfile import ZipFile

from orbitrisk.catalog import (
    fields,
    network_history,
    network_imagery,
    risks_sentinel,
    training,
    wine_fusion,
    wine_network,
    wine_risks,
)
from orbitrisk.catalog.parcel_scenes import save
from orbitrisk.catalog.parcel_sites import SITES
from orbitrisk.timeseries import forecast, signal_features, wine_local_models
from orbitrisk.timeseries import wine_fusion as previous
from orbitrisk.timeseries import wine_network as models

Data = dict[str, Any]


def _modis(code: str, year: int) -> Data | None:
    """Independent of moisture coverage. Use homologous April-May pairs, never future years."""
    table = training.load().tables["ndvi"]
    current = table[code, year, 5]
    years = [y for y in range(year - 5, year) if signal_features._vegetation(table[code, y, 5])]
    if not signal_features._vegetation(current) or len(years) < 3:
        return None
    x = {"ndvi": current["ndvi"]}
    for key, source in (("ndvi_anomaly", "ndvi"), ("growth_anomaly", "delta")):
        x[key] = round(current[source] - fmean(table[code, y, 5][source] for y in years), 6)
    return dict(years=years, x=x)


class Observations:
    def __init__(self, base: Data):
        self.locations: Data = {
            s["code"]: dict(
                name=SITES[s["code"]][0],
                group="initial",
                lon=SITES[s["code"]][1],
                lat=SITES[s["code"]][2],
            )
            for s in base["sites"]
            if s["vineyard"]
        }
        self.table = {k: v for k, v in risks_sentinel.load().items() if k[2] == 5}
        for site in network_imagery.report()["sites"]:
            code = site["code"]
            if code in self.locations:
                raise ValueError("Site viticole dupliqué.")
            self.locations[code] = dict(group="new", **{k: site[k] for k in ("name", "lon", "lat")})
        extra = network_imagery.load()
        if self.table.keys() & extra.keys() or any(
            self.locations[c]["group"] != "new" or y not in models.YEARS or m != 5
            for c, y, m in extra
        ):
            raise ValueError("Séries complémentaires incompatibles.")
        self.table.update(extra)
        self.sentinel: dict[str, Data | None] = {}
        self.modis: dict[str, Data | None] = {}

    def read(self, code: str, year: int, cutoff: date, panel: str) -> Data | None:
        if code not in self.locations:
            return None
        key = f"{code}-{year}"
        if panel == "modis":
            if key not in self.modis:
                self.modis[key] = _modis(code, year)
            return self.modis[key]
        dated = panel == "dated"
        key += "-" + (cutoff.isoformat() if dated else "retrospective")
        if key not in self.sentinel:
            self.sentinel[key] = risks_sentinel.project(
                self.table, code, year, models.HORIZON, cutoff, dated
            )
        return self.sentinel[key]

    def signals(self, code: str, year: int, h: int, cutoff: date, panel: str) -> Data:
        if (
            h != models.HORIZON
            or cutoff.month != h
            or year > cutoff.year
            or panel not in models.MODELS
        ):
            raise ValueError("Mois, année ou volet incompatible.")
        if code not in self.locations:
            return dict(reason=models.OUTSIDE)
        source = self.read(code, year, cutoff, panel)
        if source is None:
            reason = {
                "dated": "Aucune image de mai exploitable et publiée avant le 1er juillet.",
                "retrospective": "Aucune image de mai exploitable sur les vignes.",
                "modis": "Paire avril-mai incomplète ou moins de trois années MODIS valides.",
            }[panel]
            return dict(reason=reason)
        x = source["x"]
        if panel == "modis":
            x = {k: x[k] for k in wine_local_models.VEGETATION}
        return dict(x=x, available=source.get("available"), reason=None)

    def display(self, code: str, year: int) -> Data:
        output = {}
        for panel in models.MODELS:
            signal = self.read(code, year, date(year, models.HORIZON, 1), panel)
            if signal:
                output[panel] = {k: v for k, v in signal.items() if k != "shots"}
        return output


def calculate() -> tuple[Data, dict[str, bytes]]:
    import sklearn

    base = wine_fusion.report()
    risks = wine_risks.report()
    if base["risks_sha256"] != risks["version"]:
        raise ValueError("Édition météo différente de la phase 45.")
    folds, reference = network_history.build()
    with ZipFile(wine_risks.SNAPSHOT) as z:
        features = fields._verified(z, "features.json", base["files"]["features.json"])
    samples = {}
    for key, sample in json.loads(features).items():
        station, year, h = key.split("-")
        if int(h) == models.HORIZON:
            samples[station, int(year), int(h)] = sample
    obs = Observations(base)
    stations = {s["code"]: s["station"] for s in reference["sites"]}

    def prepare(fold: Data) -> tuple[dict[str, list[Data]], set[str]]:
        accepted, _, _, excluded = network_history.prepare(fold, samples, stations)
        return accepted, excluded

    results, fits = models.replay(folds, prepare, obs.signals)
    sites = models.join(reference, results, obs.locations, obs.display)
    audit = {
        "folds.json": forecast._json(folds),
        "models.json": forecast._json(fits),
        "sentinel.json": forecast._json(obs.sentinel),
        "modis.json": forecast._json(obs.modis),
    }
    hashes = {k: hashlib.sha256(v).hexdigest() for k, v in audit.items()}
    for key in ("features.json", "boundaries.geojson"):
        hashes[key] = base["files"][key]
    for path in wine_network.INPUTS:
        key = "inputs/" + path.name
        hashes[key] = hashlib.sha256(path.read_bytes()).hexdigest()
        if key in base["files"] and hashes[key] != base["files"][key]:
            raise ValueError(f"Source différente du bilan de référence pour {path.name}.")
    data = dict(
        schema=1,
        crop="wine",
        horizon=models.HORIZON,
        years=reference["years"],
        fusion_sha256=base["version"],
        files=hashes,
        legends=base["legends"],
        locations=obs.locations,
        sites=sites,
        models=models.MODELS,
        **models.evaluate(sites, previous.rows(base["sites"], "dated")),
        policy=base["policy"]
        | dict(
            sklearn=sklearn.__version__,
            station_available=reference["station_available"],
            retro_only=["modis", "station_before_2021"],
        ),
    )
    return data, audit


def build(output: Path = wine_network.SNAPSHOT, *, verify: bool = False) -> None:
    data, audit = calculate()
    with TemporaryDirectory(dir=output.parent) as tmp:
        path = Path(tmp) / output.name
        with ZipFile(path, "w") as archive:
            for k, raw in audit.items():
                save(archive, k, raw)
            save(archive, "report.json", forecast._json(data))
        if verify:
            with ZipFile(path) as new, ZipFile(output) as old:
                if new.namelist() != old.namelist() or any(
                    new.read(k) != old.read(k) for k in new.namelist()
                ):
                    raise ValueError("Écart avec les résultats du réseau viticole.")
        else:
            path.replace(output)
            wine_network.report.cache_clear()
    print(json.dumps({k: data[k] for k in ("summary", "paired", "balanced")}, indent=2))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--verify", action="store_true", help="Recalculer sans modifier les fichiers.")
    build(verify=cli.parse_args().verify)
