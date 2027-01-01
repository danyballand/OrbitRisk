"""A fixed spatial cohort for climate, soils, elevation, water and observed land cover."""

import csv
import hashlib
import io
import json
from functools import lru_cache
from pathlib import Path
from typing import Any
from zipfile import ZipFile

import numpy as np
from numpy.typing import NDArray

from orbitrisk.catalog import earth_grid, earth_reference, harvest
from orbitrisk.catalog.earth import _raster
from orbitrisk.catalog.fields import _verified
from orbitrisk.catalog.parcel_scenes import save
from orbitrisk.catalog.signals import csv_table
from orbitrisk.timeseries import land
from orbitrisk.timeseries.climate_shift import PROFILES, YEARS
from orbitrisk.timeseries.forecast import _json

Data = dict[str, Any]
SNAPSHOT = Path(__file__).with_name("land_inputs.zip")
EPOCHS = [2003, 2007, 2011, 2015, 2019]
STATIC = ("ph", "clay", "awc", "elevation", "slope")


def load(path: Path = SNAPSHOT) -> Data:
    grid = earth_grid.load()
    mask = grid["mask"]
    row, col = np.nonzero(mask)
    n = len(row)
    result: Data = {}
    with ZipFile(path) as z:
        info = json.loads(z.read("manifest.json"))
        if (
            info["schema"] != 1
            or info["years"] != list(YEARS)
            or info["epochs"] != EPOCHS
            or info["climate"] != grid["meta"]["sha256"]
            or info["inputs"] != json.loads(path.with_name("land_inputs.json").read_bytes())
        ):
            raise ValueError("Édition des ressources incompatible.")

        def read(name: str) -> bytes:
            return _verified(z, name, info["sha256"][name])

        result["departments"] = json.loads(read("departments.json"))
        for k in (*STATIC, "crop", "rain", "long", "short", "gap_long", "gap_short"):
            values = np.load(io.BytesIO(read(k + ".npy")), allow_pickle=False).astype(float)
            shape = (n,) if k in STATIC else (len(EPOCHS) if k == "crop" else len(YEARS), n)
            if values.shape != shape or np.isinf(values).any():
                raise ValueError("Grilles de ressources décalées.")
            if k in ("short", "long"):
                values /= 100
            elif k == "rain" or k.startswith("gap_"):
                if k.startswith("gap_"):
                    values[values == 65535] = np.nan
                values /= 10
            result[k] = values
    result.update(meta=info, row=row, col=col, ids=row // 4 * 180 + col // 4)
    edges = np.deg2rad(np.arange(90, -90.5, -0.5))
    result["area"] = -np.diff(np.sin(edges))[row] * np.deg2rad(0.5) * 6371.0088**2
    return result


@lru_cache(maxsize=1)
def report() -> Data:
    data = load()
    grid = earth_grid.load()
    valid = land.common(data)
    weights = data["area"][valid]
    ids = data["ids"][valid]
    area = np.bincount(ids, weights=weights, minlength=16200)
    active = np.flatnonzero(area > 0)
    excluded = np.flatnonzero((grid["land"].ravel() > 0) & (area == 0))
    with ZipFile(earth_reference.SNAPSHOT) as z:
        names = json.loads(
            _verified(z, "names.json", json.loads(z.read("sources.json"))["files"]["names.json"])
        )

    def means(values: NDArray[Any], digits: int = 2) -> list[Any]:
        def mean(v: NDArray[Any]) -> list[Any]:
            x = v[valid]
            finite = np.isfinite(x)
            numerator = np.bincount(
                ids[finite], weights=weights[finite] * x[finite], minlength=16200
            )[active]
            denom = np.bincount(ids[finite], weights=weights[finite], minlength=16200)[active]
            avg = np.divide(numerator, denom, out=np.zeros_like(numerator), where=denom > 0)
            return [
                x if ok else None
                for x, ok in zip(avg.round(digits).tolist(), denom > 0, strict=True)
            ]

        if values.ndim == 1:
            return mean(values)
        return np.array([mean(v) for v in values]).T.tolist()  # type: ignore[no-any-return]

    layers = {k: means(data[k]) for k in (*STATIC, "crop", "gap_long", "gap_short")}
    cells = [
        dict(
            id=i,
            lat=89 - i // 180 * 2,
            lon=i % 180 * 2 - 179,
            name=names.get(str(i), "Littoral et îles"),
            area=round(float(area[i]), 4),
            quality=round(100 * float(area[i] / grid["land"].flat[i]), 2),
            **{k: v[j] for k, v in layers.items()},
        )
        for j, i in enumerate(active.tolist())
    ]
    dataset, version = harvest.load()
    results = {}
    for key in PROFILES:
        features = land.signals(data, key)
        screens = land.screens(*features)
        shares = np.stack([means(gates * 100.0) for gates in screens], axis=1)
        crop = "wine" if key == "pinot" else key
        observations = {
            (r.department, r.year): r.yield_ha
            for r in dataset.records
            if r.crop == crop and r.yield_ha is not None
        }
        results[key] = dict(
            shares=shares.tolist(),
            backtest=land.evaluate(data, valid, features, observations),
            crop=crop,
            unit="hl/ha" if crop == "wine" else "t/ha",
        )
    summary = dict(
        area=float(area.sum()),
        land=float(grid["land"].sum()),
        climate=float(grid["area"].sum()),
        pixels=int(valid.sum()),
        initial=len(valid),
        cells=len(cells),
        excluded=len(excluded),
    )
    out = dict(
        schema=1,
        grid=dict(rows=90, cols=180, step=2),
        cells=cells,
        summary=summary,
        source="CRU-TS v4.10 · GGCMI/HWSD · WorldClim · GLAD",
        excluded=excluded.tolist(),
        years=list(YEARS),
        epochs=EPOCHS,
        periods=list(land.PERIODS),
        profiles=PROFILES,
        site=land.SITE,
        caps=list(land.CAPS),
        minimum=land.CLIMATE_MIN,
        results=results,
        inputs=data["meta"],
        harvest=version,
        harvestSources={k: v.model_dump(mode="json") for k, v in dataset.sources.items()},
    )
    return out | dict(version=hashlib.sha256(_json(out)).hexdigest())


def _tables(d: Data) -> dict[str, bytes]:
    metrics, observed = [], []
    for profile, result in d["results"].items():
        for i, c in enumerate(d["cells"]):
            for year, shares in zip(d["periods"], result["shares"][i], strict=True):
                metrics.append(
                    dict(
                        profile=profile,
                        id=c["id"],
                        start=year - 9,
                        end=year,
                        climate=shares[0],
                        soil=shares[1],
                        slope=shares[2],
                        **{f"max_{g}mm": val for g, val in zip(d["caps"], shares[3:], strict=True)},
                    )
                )
        for r in result["backtest"]["rows"]:
            observed.append(
                dict(
                    profile=profile,
                    crop=result["crop"],
                    unit=result["unit"],
                    **{k: v for k, v in r.items() if k != "x"},
                    **{f"x{i}": value for i, value in enumerate(r["x"], 1)},
                )
            )
    out = io.StringIO(newline="")
    writer = csv.writer(out)
    writer.writerow(["id", "year", "gap_long_mm", "gap_short_mm"])
    for c in d["cells"]:
        writer.writerows(
            (c["id"], y, a, b) for y, a, b in zip(YEARS, c["gap_long"], c["gap_short"], strict=True)
        )
    return {
        "potential.csv": csv_table(metrics),
        "backtests.csv": csv_table(observed),
        "water.csv": out.getvalue().encode(),
    }


def _maps(d: Data) -> dict[str, bytes]:
    cells = d["cells"]
    ids = [r["id"] for r in cells]

    def layer(vals: list[Any]) -> NDArray[np.float32]:
        field = np.full(earth_grid.SHAPE, -9999, dtype=np.float32)
        field.flat[ids] = [-9999 if v is None else v for v in vals]
        return field

    bands = {k: layer([r[k] for r in cells]) for k in (*STATIC, "quality", "area")}
    bands.update(
        {f"crop_{yr}": layer([c["crop"][i] for c in cells]) for i, yr in enumerate(EPOCHS)}
    )
    mask = earth_grid.load()["mask"]
    footprint = np.full(mask.shape, -9999.0, dtype=np.float32)
    footprint[mask] = land.common(load()).astype(float)
    files = {"site.tif": _raster(bands, 2), "support.tif": _raster({"retained": footprint}, 0.5)}
    for name, result in d["results"].items():
        files[name + ".tif"] = _raster(
            {
                f"{y}_{cap}mm": layer([r[i][3 + j] for r in result["shares"]])
                for i, y in enumerate(land.PERIODS)
                for j, cap in enumerate(land.CAPS)
            },
            2,
        )
    return files


README = """OrbitRisk · Potentiel agricole · comparaisons rétrospectives

Chaque id est un numéro de maille de 2° depuis le nord-ouest, ligne × 180 + colonne.
site.tif contient les moyennes disponibles de pH, argile (%), capacité de rétention
indicative (mm, classes HWSD non nulles), altitude (m), pente (°), la part retenue
de la terre CRU (%), sa surface (km²) et cinq parts de cultures herbacées (%).
Les périodes de quatre ans sont désignées par leur dernière année.
support.tif (0,5°) distingue les pixels conservés (1) des pixels climatiques
exclus du croisement (0). -9999 signifie hors champ. Tous les rasters sont en WGS84.
water.csv donne par saison la somme des déficits mensuels positifs PET moins pluie.
La saison longue dure sept mois à partir d’avril au nord, octobre au sud.
La saison courte en compte quatre. L’année est celle de fin de saison.

potential.csv donne les parts de surface (%) après chaque filtre cumulatif.
Score climatique moyen sur dix saisons ≥ 70, pH et argile du profil, puis pente.
Les quatre dernières colonnes ajoutent chacune un plafond différent de déficit
moyen en mm. Les bandes des GeoTIFF par profil donnent ces quatre scénarios par
décennie. Les seuils sont exploratoires. Les cultures observées, la capacité en
eau et l’altitude restent indépendantes du filtre. La carte ne détermine ni
la surface cultivable ni les besoins d’irrigation.

backtests.csv compare les rendements de 2020 à 2025 à la moyenne des cinq
campagnes précédentes puis à trois régressions ridge. Les variables x1 à x4
sont des écarts à cette même fenêtre du score annuel, du déficit, puis de ces
deux mesures multipliées par le masque sol et pente avant agrégation.
Chaque modèle est ajusté uniquement sur les campagnes antérieures. Le profil
pinot et la vigne partagent la même récolte toutes catégories confondues.
La pluie de l’année entière inclut des mois après la récolte. Exercice rétrospectif.
Les résultats ne constituent pas une prévision disponible en début de campagne.

CRU-TS v4.10 · Climatic Research Unit, University of East Anglia
https://crudata.uea.ac.uk/cru/data/hrg/cru_ts_4.10/
Harris et al. (2020) https://doi.org/10.1038/s41597-020-0453-3
Base dérivée CRU-TS sous ODbL 1.0, contenus sous DbCL 1.0.
https://opendatacommons.org/licenses/odbl/1-0/
https://opendatacommons.org/licenses/dbcl/1-0/
GGCMI phase 3 · HWSD 1.2 · ISIMIP https://doi.org/10.48364/ISIMIP.942125
WorldClim 2.1 · altitude SRTM https://www.worldclim.org/data/worldclim21.html
GLAD · University of Maryland · Landsat https://www.glad.umd.edu/dataset/croplands
Récoltes DGDDI et Agreste · limites Etalab 2019 · repères Natural Earth.
manifest.json contient la provenance et les résultats. sha256.json permet
de contrôler l’intégrité des fichiers non compressés.
"""


@lru_cache(maxsize=1)
def bundle() -> bytes:
    d = report()
    files = _tables(d) | _maps(d) | {"manifest.json": _json(d), "LIRE.txt": README.encode()}
    files["sha256.json"] = _json({k: hashlib.sha256(v).hexdigest() for k, v in files.items()})
    out = io.BytesIO()
    with ZipFile(out, "w") as archive:
        for name, raw in files.items():
            save(archive, name, raw)
    return out.getvalue()
