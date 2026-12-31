"""Common fixed administrative boundaries for the training data sources."""

import hashlib
import json
from pathlib import Path
from urllib.request import urlopen

from shapely.geometry import shape
from shapely.geometry.base import BaseGeometry

from orbitrisk.catalog.harvest import DEPARTMENTS

URL = (
    "https://etalab-datasets.geo.data.gouv.fr/contours-administratifs/2025/geojson/"
    "departements-1000m.geojson"
)
DIGEST = "c4be02f0454addb63d8a327d008fe983561d3e063340825f953b3a4e59a2198f"
PATH = Path("data/cache/training/departments.geojson")


def zones() -> dict[str, BaseGeometry]:
    if PATH.exists():
        raw = PATH.read_bytes()
    else:
        with urlopen(URL, timeout=40) as response:
            raw = response.read(5_000_000)
    if hashlib.sha256(raw).hexdigest() != DIGEST:
        raise ValueError("Édition des contours Etalab non reconnue.")
    if not PATH.exists():
        PATH.parent.mkdir(parents=True, exist_ok=True)
        PATH.write_bytes(raw)
    result = {}
    for feature in json.loads(raw)["features"]:
        code = feature["properties"]["code"]
        if code in DEPARTMENTS:
            geom = shape(feature["geometry"])
            result[code] = geom if geom.is_valid else geom.buffer(0)
    if result.keys() != DEPARTMENTS or any(g.is_empty or not g.is_valid for g in result.values()):
        raise ValueError("Couverture départementale incomplète.")
    return result
