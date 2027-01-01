"""Annual French PAC declarations from the IGN Géoplateforme WFS in Lambert-93.

The parcel ID belongs to one campaign. The public RPG records crop families,
not observed harvests, and cannot separate grain maize from silage maize.
"""

import hashlib
import json
import re
import xml.etree.ElementTree as ET
from functools import lru_cache
from threading import Lock
from typing import Any
from urllib.parse import urlencode
from urllib.request import urlopen

import shapely
from pyproj import Transformer
from shapely.geometry import box, mapping, shape

WFS = "https://data.geopf.fr/wfs/ows"
CAPABILITIES = f"{WFS}?SERVICE=WFS&VERSION=2.0.0&REQUEST=GetCapabilities"
REFERENCE = (
    "https://data.geopf.fr/annexes/ressources/documentation/REF_CULTURES_GROUPES_CULTURES_2024.csv"
)
CRS = "EPSG:2154"
PROJECT = Transformer.from_crs(4326, 2154, always_xy=True)
PAGE_SIZE = 1500
MAX_PAGES = 4
MAX_BYTES = 12_000_000
_catalog_lock = Lock()
CODES = {
    "BTH": ("wheat", "1"),
    "BTP": ("wheat", "1"),
    "MIS": ("maize", "2"),
    "VRC": ("wine", "21"),
    "PTC": ("potato", "25"),
    "CAR": ("carrot", "25"),
}
Data = dict[str, Any]


def _read(url: str, limit: int) -> bytes:
    with urlopen(url, timeout=30) as response:
        raw = response.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("Réponse RPG trop volumineuse.")
    return bytes(raw)


@lru_cache(maxsize=1)
def _layer_2025() -> tuple[str, str, str]:
    """LATEST is a moving alias. Pin the title to the requested campaign."""
    raw = _read(CAPABILITIES, 9_000_000)
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as exc:
        raise ValueError("Catalogue WFS du RPG illisible.") from exc
    titles = {
        ft.findtext("{*}Name"): ft.findtext("{*}Title") or ""
        for ft in root.findall(".//{*}FeatureType")
    }
    for version in ("2025", "LATEST"):
        layer = f"RPG.{version}:parcelles_graphiques"
        title = titles.get(layer, "")
        if re.search(r"\bRPG\)\s+2025\b", title):
            return layer, title, hashlib.sha256(raw).hexdigest()
    raise ValueError("Le WFS ne confirme pas le millésime RPG 2025.")


def _page(raw: bytes) -> tuple[list[Data], int]:
    doc = json.loads(raw)
    if (
        doc["type"] != "FeatureCollection"
        or doc["crs"]["properties"]["name"] != "urn:ogc:def:crs:EPSG::2154"
    ):
        raise ValueError("Collection ou projection RPG inattendue.")
    features, matched = doc["features"], doc["numberMatched"]
    if (
        not isinstance(features, list)
        or type(matched) is not int
        or matched < 0
        or doc.get("totalFeatures", matched) != matched
        or doc["numberReturned"] != len(features)
        or len(features) > PAGE_SIZE
    ):
        raise ValueError("Décompte de parcelles RPG incohérent.")
    return features, matched


def fetch(lon: float, lat: float, year: int, *, include_early: bool = False) -> Data:
    """Read a 4.1 km square, returning whole polygons for downstream rasterization."""
    first = 2016 if include_early else 2018
    if type(year) is not int or not first <= year <= 2025:
        raise ValueError(f"Millésime RPG hors de la période {first}–2025.")
    if not (-6 <= lon <= 10 and 41 <= lat <= 52):
        raise ValueError("Centre RPG hors de France métropolitaine.")
    x, y = map(round, PROJECT.transform(lon, lat))
    bounds = [x - 2050, y - 2050, x + 2050, y + 2050]
    window = box(*bounds)
    layer = f"RPG.{year}:parcelles_graphiques"
    verification: Data = {}
    if year == 2025:
        # Concurrent first calls to lru_cache can otherwise all download the same catalog.
        with _catalog_lock:
            layer, title, digest = _layer_2025()
        verification = dict(capabilities=CAPABILITIES, title=title, capabilities_sha256=digest)
    identifier = "num_parcel" if year == 2025 else "id_parcel"
    ids: set[str] = set()
    parcels = []
    requests = []
    remaining = MAX_BYTES
    checksum = hashlib.sha256()
    total = None
    for _ in range(MAX_PAGES):
        url = (
            WFS
            + "?"
            + urlencode(
                dict(
                    SERVICE="WFS",
                    VERSION="2.0.0",
                    REQUEST="GetFeature",
                    TYPENAMES=layer,
                    SRSNAME=CRS,
                    BBOX=",".join([*map(str, bounds), CRS]),
                    OUTPUTFORMAT="application/json",
                    COUNT=PAGE_SIZE,
                    STARTINDEX=len(ids),
                    SORTBY=identifier,
                )
            )
        )
        raw = _read(url, remaining)
        checksum.update(raw)
        remaining -= len(raw)
        requests.append(dict(url=url, sha256=hashlib.sha256(raw).hexdigest(), bytes=len(raw)))
        try:
            features, matched = _page(raw)
            if (total is not None and total != matched) or matched > MAX_PAGES * PAGE_SIZE:
                raise ValueError("Pagination RPG instable ou trop volumineuse.")
            total = matched
            for f in features:
                props = f["properties"]
                key, code = props[identifier], props["code_cultu"]
                if not isinstance(key, str) or not key or key in ids:
                    raise ValueError("Identifiant RPG manquant ou dupliqué.")
                ids.add(key)
                if code not in CODES:
                    continue
                crop, group = CODES[code]
                if str(props["code_group"]).lstrip("0") != group:
                    raise ValueError("Groupe de culture RPG incohérent.")
                geometry = f["geometry"]
                if geometry["type"] not in ("Polygon", "MultiPolygon"):
                    raise ValueError("Géométrie de parcelle RPG inattendue.")
                polygon = shape(geometry)
                if not polygon.is_valid:
                    parts = shapely.get_parts(shapely.make_valid(polygon))
                    polygon = shapely.union_all([part for part in parts if part.area > 0])
                    geometry = mapping(polygon)
                if polygon.is_empty or not polygon.is_valid:
                    raise ValueError("Géométrie de parcelle RPG inexploitable.")
                if window.intersects(polygon):
                    parcels.append(dict(id=key, code=code, crop=crop, geometry=geometry))
        except (
            KeyError,
            TypeError,
            AttributeError,
            IndexError,
            shapely.errors.GEOSException,
        ) as exc:
            raise ValueError("Structure de réponse RPG invalide.") from exc
        if len(ids) == total:
            break
        if not features or len(ids) > total:
            raise ValueError("Réponse RPG tronquée ou incohérente.")
    else:
        raise ValueError("Réponse RPG tronquée.")

    source = dict(
        source="IGN / ASP · Registre parcellaire graphique · Licence Ouverte 2.0",
        url=requests[0]["url"],
        sha256=checksum.hexdigest(),
        requests=requests,
        crs=CRS,
        bbox=bounds,
        layer=layer,
        year=year,
        published=None,
        matched=total,
        selected=len(parcels),
        catalog="https://www.data.gouv.fr/datasets/rpg",
        codes=REFERENCE,
        limitations=(
            "Déclarations PAC annuelles, identifiants propres à la campagne. "
            "MIS regroupe grain et ensilage. VRC et PTC ne garantissent pas la destination "
            "vinicole ou la consommation. Date de première diffusion non vérifiée."
        ),
        **verification,
    )
    return dict(source=source, parcels=parcels)
