"""Reissue the international monthly point study or verify the archived series offline."""

import argparse
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from zipfile import ZipFile

from orbitrisk.catalog import climate_shift, world_weather
from orbitrisk.catalog.fields import _verified
from orbitrisk.catalog.parcel_scenes import save
from orbitrisk.timeseries import climate_shift as shift
from orbitrisk.timeseries.forecast import _json

Data = dict[str, Any]
# Fixed study points, not administrative centroids or locations inferred from results.
SITES = (
    ("bordeaux", "Bordelais", "France", 44.85, -0.08),
    ("dinard", "Pays de Dinard", "France", 48.58, -2.08),
    ("rennes", "Rennes", "France", 48.11, -1.68),
    ("epernay", "Épernay", "France", 49.04, 3.96),
    ("dijon", "Dijon", "France", 47.32, 5.04),
    ("brighton", "Sussex", "Royaume-Uni", 50.96, -0.14),
    ("trier", "Trèves", "Allemagne", 49.75, 6.64),
    ("vienna", "Vienne", "Autriche", 48.21, 16.37),
    ("porto", "Douro", "Portugal", 41.16, -7.79),
    ("rioja", "Rioja", "Espagne", 42.46, -2.44),
    ("asti", "Asti", "Italie", 44.90, 8.21),
    ("tokaj", "Tokaj", "Hongrie", 48.12, 21.41),
    ("tbilisi", "Tbilissi", "Géorgie", 41.72, 44.79),
    ("kofu", "Kōfu", "Japon", 35.66, 138.57),
    ("sapporo", "Sapporo", "Japon", 43.06, 141.35),
    ("yinchuan", "Yinchuan", "Chine", 38.47, 106.27),
    ("napa", "Napa", "États-Unis", 38.32, -122.30),
    ("salem", "Salem · Oregon", "États-Unis", 44.94, -123.04),
    ("kelowna", "Kelowna", "Canada", 49.89, -119.50),
    ("montreal", "Montréal", "Canada", 45.50, -73.56),
    ("serra", "Serra Gaúcha", "Brésil", -29.17, -51.52),
    ("mendoza", "Mendoza", "Argentine", -32.89, -68.84),
    ("curico", "Curicó", "Chili", -34.98, -71.24),
    ("canelones", "Canelones", "Uruguay", -34.52, -56.28),
    ("paarl", "Paarl", "Afrique du Sud", -33.73, 18.96),
    ("meknes", "Meknès", "Maroc", 33.89, -5.55),
    ("barossa", "Barossa", "Australie", -34.52, 138.96),
    ("otago", "Otago central", "Nouvelle-Zélande", -45.25, 169.39),
)


def collect() -> list[Data]:
    points = []
    for key, name, country, lat, lon in SITES:
        print(key, flush=True)
        weather = world_weather.weather(lat, lon, 1981, 2025, lambda message: None)
        monthly = weather.pop("monthly")
        weather.pop("annual")
        points.append(dict(id=key, name=name, country=country, monthly=monthly, **weather))
    return points


def calculate(points: list[Data]) -> dict[str, bytes]:
    if [tuple(p[k] for k in climate_shift.POINT) for p in points] != list(SITES) or len(
        {p["id"] for p in points}
    ) != len(points):
        raise ValueError("Échantillon géographique incomplet ou modifié.")
    sources = []
    months: list[Data] = []
    for point in points:
        if (
            point["source"] != climate_shift.SOURCE
            or not point["url"].startswith(world_weather.URL)
            or len(point["sha256"]) != 64
        ):
            raise ValueError("Source climatique incompatible.")
        sources.append({k: v for k, v in point.items() if k != "monthly"})
        months.extend(dict(id=point["id"], **r) for r in point["monthly"])
    audit = {"sources.json": _json(sources), "monthly.json": _json(months)}
    data = dict(
        schema=1,
        source=climate_shift.SOURCE,
        years=shift.YEARS,
        baseline=shift.BASELINE,
        recent=shift.RECENT,
        profiles=shift.PROFILES,
        sites=[shift.evaluate(p) for p in points],
        files={k: hashlib.sha256(v).hexdigest() for k, v in audit.items()},
    )
    return audit | {"report.json": _json(data)}


def verify(snapshot: Path = climate_shift.SNAPSHOT) -> None:
    """Reread only bundled monthly data, never contacting POWER."""
    with ZipFile(snapshot) as z:
        hashes = json.loads(z.read("report.json"))["files"]
        sources, records = (
            json.loads(_verified(z, key, hashes[key])) for key in ("sources.json", "monthly.json")
        )
        points: dict[str, Data] = {p["id"]: dict(p, monthly=[]) for p in sources}
        for row in records:
            points[row.pop("id")]["monthly"].append(row)
        rebuilt = calculate(list(points.values()))
        if sorted(rebuilt) != sorted(z.namelist()) or any(
            z.read(k) != v for k, v in rebuilt.items()
        ):
            raise ValueError("Écart avec les séries climatiques archivées.")


def build(output: Path = climate_shift.SNAPSHOT) -> None:
    files = calculate(collect())
    with TemporaryDirectory(dir=output.parent) as tmp:
        staged = Path(tmp) / output.name
        with ZipFile(staged, "w") as archive:
            for name, data in files.items():
                save(archive, name, data)
        verify(staged)
        staged.replace(output)
    climate_shift.report.cache_clear()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--collect", action="store_true", help="Lire le cache journalier ou contacter NASA POWER."
    )
    args = cli.parse_args()
    if args.collect:
        build()
    else:
        verify()
    print(climate_shift.report()["version"])
