"""Fixed department anchors for the spring weather extension.

The 2019 boundary edition is a retrospective sampling frame. Its HTTP
timestamp cannot prove that the same geometry was online at a July cutoff.
Site selection never consults yields, weather values or data completeness.
"""

import argparse
import hashlib
import json
import os
from email.utils import parsedate_to_datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any
from urllib.request import urlopen

import numpy as np
import shapely
from pyproj import Geod, Transformer
from shapely.geometry import Point, mapping, shape
from shapely.geometry.base import BaseGeometry
from shapely.ops import orient

from orbitrisk.catalog import dated_weather, harvest
from orbitrisk.catalog.parcel_sites import SITES
from orbitrisk.timeseries.fields import REGIONS

Data = dict[str, Any]
SOURCE: Data = dict(
    url=(
        "https://etalab-datasets.geo.data.gouv.fr/contours-administratifs/2019/"
        "geojson/departements-1000m.geojson"
    ),
    sha256="245c92bc7c06748df7dd81b9beaac12fc0e9f2f66a30aebb48e0f905fb192dea",
    modified="2026-05-04T10:07:39+00:00",
    edition="2019",
    retrospective=True,
)
PATH = (
    Path(os.getenv("ORBITRISK_COVERAGE_CACHE", "~/Library/Caches/OrbitRisk/coverage")).expanduser()
    / "departements-2019-1000m.geojson"
)
LAMBERT = Transformer.from_crs(4326, 2154, always_xy=True)
GEOD = Geod(ellps="WGS84")


def _read(*, fetch: bool = False) -> bytes:
    download = fetch and not PATH.exists()
    if download:
        with urlopen(SOURCE["url"], timeout=40) as response:
            stamp = response.headers.get("Last-Modified")
            if not stamp or parsedate_to_datetime(stamp).isoformat() != SOURCE["modified"]:
                raise ValueError("Édition des contours Etalab non datée ou modifiée.")
            raw = bytes(response.read(5_000_001))
    else:
        raw = PATH.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SOURCE["sha256"]:
        raise ValueError("Empreinte des contours Etalab incorrecte.")
    if download:
        PATH.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=PATH.parent, delete=False) as tmp:
            tmp.write(raw)
        Path(tmp.name).replace(PATH)
    return raw


def _anchor(code: str, geometry: BaseGeometry) -> tuple[str, float, float]:
    if code in SITES:
        return SITES[code]
    projected = shapely.transform(
        geometry, lambda xy: np.column_stack(LAMBERT.transform(xy[:, 0], xy[:, 1]))
    )
    main = max(shapely.get_parts(projected), key=lambda part: part.area)
    label, centre = "Centre du département", main.centroid
    if not main.contains(centre):
        label, centre = "Point intérieur du département", main.representative_point()
    lon, lat = LAMBERT.transform(centre.x, centre.y, direction="INVERSE")
    return label, round(lon, 6), round(lat, 6)


def _geometry(feature: Data) -> BaseGeometry:
    geometry = shape(feature["geometry"])
    if geometry.geom_type not in {"Polygon", "MultiPolygon"}:
        raise ValueError("Contour départemental non polygonal.")
    if not geometry.is_valid:
        geometry = geometry.buffer(0)
    if geometry.is_empty or not geometry.is_valid:
        raise ValueError("Contour départemental non exploitable.")
    return geometry


def boundaries() -> Data:
    """Export the same WGS 84 polygons used to place the station anchors."""
    features = []
    for f in json.loads(_read())["features"]:
        code = f["properties"]["code"]
        if code in harvest.DEPARTMENTS:
            geom = mapping(orient(_geometry(f), sign=1.0))
            features.append(
                dict(type="Feature", id=code, properties=f["properties"], geometry=geom)
            )
    return dict(type="FeatureCollection", features=features)


def _site(feature: Data) -> Data:
    props = feature["properties"]
    code = props["code"]
    if props["region"] != REGIONS[code]:
        raise ValueError("Département rattaché à une autre région.")
    geometry = _geometry(feature)
    anchor, lon, lat = _anchor(code, geometry)
    if not geometry.contains(Point(lon, lat)):
        raise ValueError(f"Site hors du département {code}.")
    distance, station = min(
        (GEOD.inv(lon, lat, x, y)[2] / 1000, k) for k, (_, x, y) in dated_weather.STATIONS.items()
    )
    name, x, y = dated_weather.STATIONS[station]
    return dict(
        code=code,
        name=props["nom"],
        region=REGIONS[code],
        pilot=code in SITES,
        lon=lon,
        lat=lat,
        anchor=anchor,
        station=station,
        station_name=name,
        station_lon=x,
        station_lat=y,
        distance_km=round(distance, 3),
    )


def sites() -> list[Data]:
    """Read the pinned cache offline. Preserve department codes including 2A and 2B."""
    result = {}
    for feature in json.loads(_read())["features"]:
        code = feature["properties"]["code"]
        if code not in harvest.DEPARTMENTS:
            continue
        if code in result:
            raise ValueError(f"Contour dupliqué pour le département {code}.")
        result[code] = _site(feature)
    if result.keys() != harvest.DEPARTMENTS:
        raise ValueError("Couverture départementale incomplète.")
    return [result[code] for code in sorted(result)]


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--verify", action="store_true", help="Vérifier le cache hors ligne.")
    if not cli.parse_args().verify:
        _read(fetch=True)
    records = sites()
    print(len(records), "départements et", len({s["station"] for s in records}), "stations.")
