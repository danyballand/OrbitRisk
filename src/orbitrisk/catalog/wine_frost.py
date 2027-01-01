"""Portable frost episodes, parcel-level observations, matched rasters and forecasts."""

import hashlib
import json
from base64 import b64decode
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from typing import Any
from zipfile import ZipFile

import numpy as np
from affine import Affine
from rasterio.features import shapes
from rasterio.io import MemoryFile
from rasterio.warp import transform_geom

from orbitrisk.catalog import fields, frost_parcels, season_metrics, wine_calendar
from orbitrisk.catalog.parcel_scenes import save
from orbitrisk.catalog.signals import csv_table
from orbitrisk.timeseries import forecast, frost_backtest, frost_pairs

Data = dict[str, Any]
SNAPSHOT = Path(__file__).with_name("wine_frost.zip")
SIDE = season_metrics.SIDE


@lru_cache(maxsize=1)
def report() -> Data:
    with ZipFile(SNAPSHOT) as z:
        body = z.read("report.json")
    data: Data = json.loads(body)
    if data["schema"] != 1 or data["crop"] != "wine" or data["side"] != SIDE:
        raise ValueError("Édition des épisodes de gel incompatible.")
    return data | dict(version=hashlib.sha256(body).hexdigest())


def _key(p: Data) -> str:
    return str(p["before"]["key"]).split("/")[-1] + "_" + str(p["after"]["date"])


def _metrics(row: Data) -> Data:
    return {
        f"{index}_{field}": value
        for index in frost_pairs.NAMES
        for field, value in row[index].items()
    }


def _coverage(item: Data) -> Data:
    return {key: item[key] for key in ("pixels", "matched", "coverage_pct")} | _metrics(item)


def _spatial(z: ZipFile, p: Data, props: Data, features: list[Data]) -> None:
    """One GeoTIFF per optical pair. Polygonise only the co-visible parcel interiors."""
    transform = Affine(*p["transform"])
    grid = p["grid"]
    layers = []
    descriptions = []
    valid = None
    for name in frost_pairs.NAMES:
        a, b = [
            np.frombuffer(b64decode(grid[name + "_" + side], validate=True), dtype="u1")
            .reshape(SIDE, SIDE)
            .astype(np.int16)
            for side in ("before", "after")
        ]
        valid = a <= 200
        for label, values in (("before", a - 100), ("after", b - 100), ("delta", b - a)):
            values[~valid] = -32768
            layers.append(values)
            descriptions.append(name + "_" + label)
    labels = np.frombuffer(b64decode(grid["labels"], validate=True), dtype="<u2").reshape(
        SIDE, SIDE
    )
    assert valid is not None
    ids = labels.astype(np.int16)
    ids[~valid] = -32768
    layers.append(ids)
    descriptions.append("parcel_label")
    with MemoryFile() as output:
        with output.open(
            driver="GTiff",
            width=SIDE,
            height=SIDE,
            count=len(layers),
            dtype="int16",
            transform=transform,
            crs=f"EPSG:{p['crs']}",
            nodata=-32768,
            compress="deflate",
        ) as ds:
            ds.write(np.stack(layers))
            ds.descriptions = tuple(descriptions)
            ds.scales = (0.01,) * 6 + (1.0,)
        save(z, "rasters/" + props["pair"] + ".tif", output.read())
    pieces: dict[int, list[Any]] = {}
    for geom, label in shapes(ids, mask=ids > 0, transform=transform):
        pieces.setdefault(int(label), []).append(geom["coordinates"])
    for parcel in p["parcels"]:
        geom = {"type": "MultiPolygon", "coordinates": pieces[parcel["label"]]}
        geometry = transform_geom(f"EPSG:{p['crs']}", "EPSG:4326", geom, precision=7)
        features.append(
            dict(
                type="Feature",
                id=props["pair"] + "_" + parcel["id"],
                geometry=geometry,
                properties=props
                | dict(parcel_id=parcel["id"], label=parcel["label"])
                | _coverage(parcel),
            )
        )


def _outputs(data: Data, z: ZipFile) -> None:
    season_rows = []
    events = []
    pairs = []
    parcels = []
    controls = []
    forecasts = []
    features: list[Data] = []
    for s in data["sites"]:
        for r in s["seasons"]:
            base = dict(
                department=s["code"], year=r["year"], mask_year=r["mask_year"], station=s["station"]
            )
            distinct = frost_backtest.unique(r)
            outcome = dict(actual=r["actual"], change_pct=r["change_pct"])
            season_rows.append(
                base
                | outcome
                | dict(
                    frost_dates=" ".join(r["frost_dates"]),
                    incomplete_months=" ".join(map(str, r["incomplete_months"])),
                    reason=r["reason"],
                    episodes=len(r["episodes"]),
                    pairs=len(distinct),
                    timely_pairs=sum(p["timely"] for p in distinct),
                )
            )
            for panel, f in r["predictions"].items():
                forecasts.append(base | outcome | dict(panel=panel, **f))
            for e in r["episodes"]:
                events.append(
                    base
                    | dict(
                        start=e["start"],
                        end=e["end"],
                        days=e["days"],
                        pairs=" ".join(_key(p) for p in e["pairs"]),
                        reason=e["reason"],
                    )
                )
            for p in distinct:
                props = base | dict(
                    pair=_key(p),
                    position=p["position"],
                    distance_km=p["distance_km"],
                    before=p["before"]["date"],
                    after=p["after"]["date"],
                    timely=p["timely"],
                )
                pairs.append(
                    props
                    | dict(
                        lon=p["lon"],
                        lat=p["lat"],
                        available=p["available"],
                        scene_before=p["before"]["scene_id"],
                        scene_after=p["after"]["scene_id"],
                        frost_dates=" ".join(p["frost_dates"]),
                        parcels=len(p["parcels"]),
                    )
                    | _coverage(p)
                )
                for parcel in p["parcels"]:
                    parcels.append(
                        props
                        | dict(parcel_id=parcel["id"], label=parcel["label"])
                        | _coverage(parcel)
                    )
                for c in p["controls"]:
                    controls.append(
                        props
                        | dict(
                            control_year=c["year"],
                            control_before=c["before"],
                            control_after=c["after"],
                            matched=c["matched"],
                        )
                        | _metrics(c)
                    )
                _spatial(z, p, props, features)
    save(
        z, "parcel_cells.geojson", forecast._json(dict(type="FeatureCollection", features=features))
    )
    for name, rows in (
        ("seasons", season_rows),
        ("episodes", events),
        ("pairs", pairs),
        ("parcels", parcels),
        ("controls", controls),
        ("forecasts", forecasts),
    ):
        save(z, name + ".csv", csv_table(rows))


README = """OrbitRisk · Vignes avant et après un gel en station · 2018–2025

Les températures SYNOP à la station peuvent différer de celles des vignes.
Comparer deux images ne prouve pas que le gel cause une variation. Le rendement
observé est départemental. Les identifiants RPG sont annuels, à lire comme du texte.

seasons.csv couvre les dix départements pilotes. missing ou une case vide ne
signifie pas zéro. incomplete_months liste les mois de température insuffisante.
episodes.csv regroupe les jours consécutifs de gel observé de mars à juin.
Une même paire peut encadrer plusieurs épisodes. pairs.csv la compte une seule
fois par fenêtre. Les images doivent précéder et suivre strictement le gel, à
21 jours maximum de chaque côté. Le champ timely indique une disponibilité
avant le 1er août de la campagne pour les images et la météo. La disponibilité
de la version exacte du registre parcellaire N−2 reste incertaine.

parcels.csv et parcel_cells.geojson décrivent les cellules communes des deux
prises sur les parcelles retenues, pas les limites cadastrales. Une fenêtre
requiert 25 cellules communes et une parcelle au moins 5, avec dans les deux cas
60 % de couverture. Les indices Sentinel-2 L2A sont arrondis au centième par
cellule de 20 m. delta vaut après moins avant. declining_pct indique la part
ayant perdu au moins 0,05, seuil descriptif sans valeur de diagnostic.
Pour chaque paire, le GeoTIFF contient sept bandes. Les six premières donnent
NDVI puis NDMI avant, après et variation, entiers multipliés par le facteur
0,01 indiqué dans les métadonnées. La septième contient label, à relier par
pair et label aux parcelles. 0 signifie non retenu. La valeur absente est −32768.

controls.csv compare avec d’autres millésimes sans gel observé sur les dates
comparées, sur les mêmes cellules valides dans les quatre images. Les dates
sont à sept jours au plus des dates initiales dans le calendrier. contrast
vaut event moins reference. Ces témoins rétrospectifs peuvent être postérieurs
à la récolte. Ils ne sont jamais fournis aux modèles.

forecasts.csv et fits.json documentent les simulations au 1er août de 2021 à
2025. Les deux probabilités visent une baisse de rendement d’au moins 10 %
par rapport aux cinq années antérieures. Le volet dated vérifie les dates des
éditions des images. retrospective admet aussi les versions ultérieures.
Les deux volets excluent la région cible et les rendements après N−2.
Les effectifs ne permettent aucune conclusion sur l’efficacité prédictive.

manifest.json décrit le rapport et les empreintes des fichiers d’audit.
Sources Douanes, SYNOP Météo-France, NOAA ISD, RPG IGN / ASP, données
Copernicus Sentinel modifiées. Les images d’indices ne sont pas en couleurs naturelles.
"""


def bundle() -> bytes:
    data = report()
    if data["calendar_sha256"] != wine_calendar.report()["version"]:
        raise ValueError("Édition des images incompatible.")
    out = BytesIO()
    with (
        ZipFile(SNAPSHOT) as src,
        ZipFile(wine_calendar.SNAPSHOT) as calendar,
        ZipFile(out, "w") as archive,
    ):
        save(archive, "manifest.json", forecast._json(data))
        for key, digest in data["files"].items():
            if key == "frost_parcels.zip":
                raw = frost_parcels.SNAPSHOT.read_bytes()
                if hashlib.sha256(raw).hexdigest() != digest:
                    raise ValueError("Édition des parcelles incompatible.")
            else:
                raw = fields._verified(src if key == "fits.json" else calendar, key, digest)
            save(archive, key, raw)
        _outputs(data, archive)
        save(archive, "LIRE.txt", README.encode())
    return out.getvalue()
