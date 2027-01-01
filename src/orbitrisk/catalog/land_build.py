"""Rebuild the four environmental layers on the retained CRU-TS half-degree pixels."""

import argparse
import calendar
import gzip
import hashlib
import io
import json
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from urllib.request import urlopen
from zipfile import ZipFile

import numpy as np
import rasterio
import shapely
from numpy.typing import NDArray
from pyproj import Transformer
from scipy.io import netcdf_file

from orbitrisk.catalog import coverage_sites, earth_grid, harvest
from orbitrisk.catalog.earth_grid_build import acquire, decode, season
from orbitrisk.catalog.parcel_scenes import save
from orbitrisk.timeseries.climate_shift import YEARS
from orbitrisk.timeseries.forecast import _json

Data = dict[str, Any]
Values = NDArray[np.float64]
Mask = NDArray[np.bool_]
SOURCES = Path(__file__).with_name("land_inputs.json")
SNAPSHOT = Path(__file__).with_name("land_inputs.zip")
EPOCHS = (2003, 2007, 2011, 2015, 2019)


def soil(path: Path, mask: Mask) -> Data:
    import h5py

    with h5py.File(path) as f:
        if not (
            np.array_equal(f["lat"][:], np.arange(89.75, -90, -0.5))
            and np.array_equal(f["lon"][:], np.arange(-179.75, 180, 0.5))
        ):
            raise ValueError("Grille HWSD incompatible.")
        out = {}
        for key, source, unit, low, high in (
            ("ph", "soil_ph", b"-", 0, 14),
            ("clay", "clay", b"percent", 0, 100),
            ("awc", "awc", b"mm", 0, 500),
        ):
            values = f[source][:].astype(float)
            if values.shape != mask.shape or f[source].attrs["units"] != unit:
                raise ValueError("Variable HWSD incompatible.")
            values[(f["issoil"][:] != 1) | (values == f[source].attrs["_FillValue"][0])] = np.nan
            if np.any((values < low) | (values > high)):
                raise ValueError("Sol hors plage.")
            if key == "awc":
                values[values == 0] = np.nan
            out[key] = values[mask].round(2)
        return out


def _check_raster(ds: Any, step: float, bounds: tuple[int, ...]) -> None:
    if (
        ds.crs.to_epsg() != 4326
        or ds.count != 1
        or not np.allclose(ds.bounds, bounds, rtol=0, atol=1e-8)
        or not np.allclose(
            tuple(ds.transform)[:6], (step, 0, bounds[0], 0, -step, bounds[3]), rtol=0, atol=1e-9
        )
    ):
        raise ValueError("Décalage de la grille du raster.")


def reduce_pixels(a: Values, north: float, factor: int) -> Values:
    """Spherical areas within a 0.5° pixel. Never substitute zero for a missing elevation."""
    height, width = a.shape
    weights = np.cos(np.deg2rad(north - (np.arange(height) + 0.5) * 0.5 / factor))[:, None]

    def group(x: Values) -> Values:
        return np.asarray(
            x.reshape(height // factor, factor, width // factor, factor).sum(axis=(1, 3))
        )

    w = group(np.isfinite(a) * weights)
    return np.divide(group(np.nan_to_num(a) * weights), w, out=np.full_like(w, np.nan), where=w > 0)


def terrain(path: Path, mask: Mask) -> Data:
    # Central differences span two source pixels. Require both neighbours on each axis.
    with rasterio.open("zip://" + str(path.resolve())) as ds:
        _check_raster(ds, 1 / 24, (-180, -90, 180, 90))
        dem = ds.read(1, masked=True).astype("float32").filled(np.nan)
    elevation = np.empty(mask.shape)
    slope = np.empty(mask.shape)
    dy = np.deg2rad(1 / 24) * 6_371_008.8
    for i in range(0, 360, 10):
        first, last = i * 12, (i + 10) * 12
        z = dem[first:last].astype(float)
        lat = 90 - (np.arange(first, last) + 0.5) / 24
        dx = dy * np.cos(np.deg2rad(lat))[:, None]
        east = (np.roll(z, -1, axis=1) - np.roll(z, 1, axis=1)) / (2 * dx)
        start = np.arange(first, last)
        south = (dem[np.minimum(start + 1, len(dem) - 1)] - dem[np.maximum(0, start - 1)]) / (
            2 * dy
        )
        grade = np.degrees(np.arctan(np.hypot(south, east)))
        grade[~np.isfinite(z)] = np.nan
        if not first:
            grade[0] = np.nan
        if last == len(dem):
            grade[-1] = np.nan
        elevation[i : i + 10] = reduce_pixels(z, 90 - i / 2, 12)
        slope[i : i + 10] = reduce_pixels(grade, 90 - i / 2, 12)
    return dict(elevation=elevation[mask], slope=slope[mask])


def crops(folder: Path, mask: Mask) -> Values:
    result = []
    for year in EPOCHS:
        cells = np.full(mask.shape, np.nan)
        with rasterio.open(folder / f"Global_cropland_3km_{year}.tif") as ds:
            _check_raster(ds, 0.025, (-170, -60, 180, 70))
            if ds.dtypes[0] != "uint8" or ds.nodata is not None:
                raise ValueError("Codage GLAD inattendu.")
            for i in range(0, 260, 10):
                values = ds.read(1, window=((i * 20, (i + 10) * 20), (0, 14000))).astype(float)
                if values.max() > 100:
                    raise ValueError("Part de cultures hors plage.")
                cells[40 + i : 50 + i, 20:] = reduce_pixels(values, 70 - i / 2, 20)
        result.append(cells[mask])
    return np.vstack(result)


def pet_months(path: Path, start: int, end: int, mask: Mask) -> Values:
    with gzip.open(path) as src:
        raw = src.read(135_000_001)
    if len(raw) > 135_000_000:
        raise ValueError("Fichier PET trop grand.")
    with netcdf_file(io.BytesIO(raw), mmap=False) as ds:
        v = ds.variables
        months = [(y, m) for y in range(start, end + 1) for m in range(1, 13)]
        dates = [date(1900, 1, 1) + timedelta(days=float(day)) for day in v["time"].data]
        if (
            v["time"].units != b"days since 1900-1-1"
            or [(d.year, d.month) for d in dates] != months
            or v["pet"].units != b"mm/day"
            or v["pet"].dimensions != ("time", "lat", "lon")
            or not np.array_equal(v["lat"].data, np.arange(-89.75, 90, 0.5))
            or not np.array_equal(v["lon"].data, np.arange(-179.75, 180, 0.5))
        ):
            raise ValueError("Calendrier, axes ou unités PET incompatibles.")
        pet = v["pet"].data[:, ::-1][:, mask].astype(float)
        pet[pet == v["pet"]._FillValue] = np.nan
    if not (np.isnan(pet) | ((pet >= 0) & (pet <= 40))).all():
        raise ValueError("PET hors plage ou absente sur la surface fixe.")
    return np.asarray(pet * np.array([calendar.monthrange(*m)[1] for m in months])[:, None])


def climate(source: Path, cache: Path, grid: Data, collect: bool) -> Data:
    mask = grid["mask"]
    south = np.nonzero(mask)[0] >= 180
    checks = {r["url"]: r["sha256"] for r in grid["meta"]["files"]}
    days = np.array([calendar.monthrange(1981 + i // 12, 1 + i % 12)[1] for i in range(540)])
    output: Data = {}
    for var in ("pre", "tmp"):
        frames = []
        for start, end in earth_grid.PERIODS:
            url = earth_grid.source_url(var, "dat", start, end)
            raw, _ = acquire(cache, url, collect, checks[url])
            land, values = decode(raw, 12 * (end - start + 1), "dat", var)
            if (mask[::-1] & ~land).any():
                raise ValueError("Masque météo incompatible.")
            # ASCII rows run south to north. Select columns in northern display order.
            row, col = np.nonzero(mask)
            ids = (land.ravel().cumsum() - 1).reshape(land.shape)[359 - row, col]
            frame = values[:, ids].astype(float) / 10
            if var == "pre":
                output.setdefault("rain", []).extend(frame.reshape(-1, 12, len(row)).sum(axis=1))
                pet = pet_months(
                    source / f"cru_ts4.10.{start}.{end}.pet.dat.nc.gz", start, end, mask
                )
                frame = np.maximum(pet - frame, 0.0)
            frames.append(frame)
        values_all = np.concatenate(frames)
        del frames
        for kind, n in (("long", 7), ("short", 4)):

            def calc(
                months: slice, data: Values = values_all, total: bool = var == "pre"
            ) -> Values:
                vals = data[months]
                if total:
                    return np.asarray(vals.sum(axis=0))
                return np.asarray(np.average(vals, axis=0, weights=days[months]))

            output[("gap_" if var == "pre" else "") + kind] = np.array(
                [
                    np.where(south, calc(season(y, True, n)), calc(season(y, False, n)))
                    for y in YEARS
                ]
            )
        del values_all
    output["rain"] = np.asarray(output["rain"][1:])
    return output


def departments(mask: Mask, collect: bool) -> list[Data]:
    """Clip the 0.5° squares to fixed department borders, by equal-area overlap."""
    features = json.loads(coverage_sites._read(fetch=collect))["features"]
    project = Transformer.from_crs(4326, 6933, always_xy=True)
    y, x = np.nonzero(mask)
    lon, lat = x / 2 - 180, 90 - y / 2
    squares = shapely.box(lon, lat - 0.5, lon + 0.5, lat)
    tree = shapely.STRtree(squares)

    def area(shapes: Any) -> Any:
        return shapely.area(shapely.transform(shapes, project.transform, interleaved=False)) / 1e6

    result = []
    for feature in features:
        props = feature["properties"]
        if props["code"] not in harvest.DEPARTMENTS:
            continue
        shape = shapely.make_valid(shapely.geometry.shape(feature["geometry"]))
        ids = np.sort(tree.query(shape, predicate="intersects"))
        overlap = area(shapely.intersection(squares[ids], shape))
        result.append(
            dict(
                code=props["code"],
                name=props["nom"],
                area=float(area(shape)),
                pixels=[[int(i), float(w)] for i, w in zip(ids, overlap, strict=True) if w > 0],
            )
        )
    if {r["code"] for r in result} != harvest.DEPARTMENTS:
        raise ValueError("Départements incomplets.")
    return sorted(result, key=lambda r: r["code"])


def build(folder: Path, cache: Path, output: Path, collect: bool = False) -> None:
    inputs = json.loads(SOURCES.read_bytes())
    for name, item in inputs.items():
        path = folder / name
        if not path.exists() and collect:
            with urlopen(item["url"], timeout=120) as remote:
                raw = remote.read(item["bytes"] + 1)
            if hashlib.sha256(raw).hexdigest() != item["sha256"]:
                raise ValueError(f"Source incompatible · {name}")
            folder.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
        if hashlib.sha256(path.read_bytes()).hexdigest() != item["sha256"]:
            raise ValueError(f"Source incompatible · {name}")
    grid = earth_grid.load()
    mask = grid["mask"]
    fields = soil(folder / "hwsd_soil_data_all_land.nc", mask)
    fields.update(terrain(folder / "wc2.1_2.5m_elev.zip", mask))
    fields["crop"] = crops(folder, mask)
    print("Cartes de référence prêtes", flush=True)
    fields.update(climate(folder, cache, grid, collect))
    parts = {"departments.json": _json(departments(mask, collect))}
    for key, a in fields.items():
        # Signed centi-degrees, unsigned tenths of mm. Keep NaNs on the ancillary layers.
        if key in ("long", "short", "gap_long", "gap_short", "rain"):
            degree = key in ("long", "short")
            v = np.rint(a * (100 if degree else 10))
            dtype = np.dtype("<i2" if degree else "<u4" if key == "rain" else "<u2")
            if key.startswith("gap_"):
                if np.any(v >= 65535):
                    raise ValueError("Déficit hors plage.")
                v = np.where(np.isnan(v), 65535, v)
            if not ((v >= np.iinfo(dtype).min) & (v <= np.iinfo(dtype).max)).all():
                raise ValueError(f"Valeurs incompatibles · {key}")
            packed = v.astype(dtype)
        else:
            packed = a.astype("<f4")
        buf = io.BytesIO()
        np.save(buf, packed, allow_pickle=False)
        parts[key + ".npy"] = buf.getvalue()
    meta = dict(
        schema=1,
        climate=grid["meta"]["sha256"],
        inputs=inputs,
        borders=coverage_sites.SOURCE,
        years=YEARS,
        epochs=EPOCHS,
        sha256={k: hashlib.sha256(v).hexdigest() for k, v in parts.items()},
    )
    with TemporaryDirectory(dir=output.parent) as temp:
        dest = Path(temp) / "inputs.zip"
        with ZipFile(dest, "w") as archive:
            save(archive, "manifest.json", _json(meta))
            for name, raw in parts.items():
                save(archive, name, raw)
        dest.replace(output)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--folder", type=Path, required=True)
    cli.add_argument("--climate", type=Path, required=True)
    cli.add_argument("--output", type=Path, default=SNAPSHOT)
    cli.add_argument("--collect", action="store_true")
    args = cli.parse_args()
    build(args.folder, args.climate, args.output, args.collect)
