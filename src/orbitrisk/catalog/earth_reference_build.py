"""Extract fixed comparison footprints from the four phase 20 studies and Natural Earth."""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any
from zipfile import ZipFile

import numpy as np
import shapely

from orbitrisk.catalog.parcel_scenes import save
from orbitrisk.timeseries import atlas, climate_shift
from orbitrisk.timeseries.forecast import _json

REGIONS = {
    "bretagne": "ac09f481328b55f9e1011475cce9428540616c3ee2d67cb0901984cc6caeca71",
    "gironde": "24658c9b2af5e4a67ec04005c0be46b2a62c0844fd498cf2fc60430a9c25ce86",
    "marne": "57a32b0aa756d6a095fd25c69580e6f0aea1b4a1647bfc51f074cfc60f718138",
    "serra": "d005067a0e1e68457db3f1a67beb4efa93255b9bd820b5c1cfcf09e565e053ef",
}
COUNTRIES = "https://naturalearth.s3.amazonaws.com/110m_cultural/ne_110m_admin_0_countries.zip"
DIGEST = "0f243aeac8ac6cf26f0417285b0bd33ac47f1b5bdb719fd3e0df37d03ea37110"
SNAPSHOT = Path(__file__).with_name("earth_reference.zip")


def names(archive: Path) -> dict[str, str]:
    """Label by the most frequent country at 0.5° pixel centres. No assignment of areas."""
    if hashlib.sha256(archive.read_bytes()).hexdigest() != DIGEST:
        raise ValueError("Édition Natural Earth inattendue.")
    output = subprocess.check_output(
        [
            "ogr2ogr",
            "-f",
            "GeoJSON",
            "-select",
            "NAME_FR",
            "/vsistdout/",
            "/vsizip/" + str(archive.resolve()),
        ]
    )
    selected: dict[str, str] = {}
    x, y = np.meshgrid(np.arange(-179.75, 180, 0.5), np.arange(89.75, -90, -0.5))
    counts = np.zeros((90, 180), dtype=int)
    for feature in json.loads(output)["features"]:
        polygon = shapely.geometry.shape(feature["geometry"])
        inside = shapely.contains_xy(polygon, x, y)
        n = inside.reshape(90, 4, 180, 4).sum(axis=(1, 3))
        for i in np.flatnonzero(n > counts):
            selected[str(i)] = feature["properties"]["NAME_FR"]
        counts = np.maximum(n, counts)
    return selected


def regional(key: str) -> dict[str, Any]:
    raw = atlas.load(key)
    if not raw:
        raise ValueError("Rapport régional de la phase 20 introuvable.")
    data = json.loads(raw)
    if data["years"][1:] != list(climate_shift.YEARS):
        raise ValueError("Années régionales incompatibles.")
    cells = [f["properties"] for f in data["cells"]]
    return dict(
        name=data["query"]["name"],
        version=key,
        weather=data["weather"],
        codes=[p["code"] for p in cells],
        km2=[p["km2"] for p in cells],
        **{var: data["layers"][var][1:] for var in ("rain", "temp_long", "temp_short")},
    )


def build(archive: Path, output: Path) -> None:
    content = {"names.json": _json(names(archive))}
    content.update({k + ".json": _json(regional(v)) for k, v in REGIONS.items()})
    provenance = dict(
        countries=COUNTRIES,
        sha256=DIGEST,
        regions=REGIONS,
        files={k: hashlib.sha256(v).hexdigest() for k, v in content.items()},
    )
    with ZipFile(output, "w") as z:
        for name, blob in content.items():
            save(z, name, blob)
        save(z, "sources.json", _json(provenance))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("archive", type=Path, help=COUNTRIES)
    cli.add_argument("--output", type=Path, default=SNAPSHOT)
    args = cli.parse_args()
    build(args.archive, args.output)
