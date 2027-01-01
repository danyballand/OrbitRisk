"""Build the local comparison grid from the CRU-TS v4.10 ASCII release."""

import argparse
import calendar
import gzip
import hashlib
import io
import json
import tempfile
from pathlib import Path
from typing import Any
from urllib.request import urlopen
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

import numpy as np
from numpy.typing import NDArray

from orbitrisk.catalog import earth_grid as grid
from orbitrisk.timeseries.climate_shift import YEARS

Ints = NDArray[np.int32]
Mask = NDArray[np.bool_]
Data = dict[str, Any]
MONTHS = 540  # January 1981 to December 2025
MAX_BYTES = 25_000_000


def decode(raw: bytes, months: int, kind: str, var: str) -> tuple[Mask, Ints]:
    """Validate all ASCII rows before taking the fixed land footprint."""
    width = 720 * 8 + 1
    expected = months * 360 * width
    with gzip.GzipFile(fileobj=io.BytesIO(raw)) as stream:
        text = stream.read(expected + 1)
    if len(text) != expected or text[width - 1 :: width] != b"\n" * (months * 360):
        raise ValueError("Dimensions de l’archive CRU-TS incorrectes.")
    # Rainfall is in tenths of a millimetre and can exceed int16.
    values = np.fromstring(text, dtype=np.int32, sep=" ").reshape(months, 360, 720)
    land = values[0] != -999
    if not np.all((values != -999) == land) or not land.any():
        raise ValueError("Masque terrestre CRU-TS incohérent.")
    rows = values[:, land]
    low, high = (0, 8) if kind == "stn" else ((-950, 800) if var == "tmp" else (0, 100_000))
    if rows.min() < low or rows.max() > high:
        raise ValueError("Mesure CRU-TS hors plage.")
    return land, rows


def acquire(folder: Path, url: str, collect: bool, expected: str) -> tuple[bytes, Data]:
    path = folder / url.rsplit("/", 1)[1]
    if path.exists():
        raw = path.read_bytes()
    elif collect:
        with urlopen(url, timeout=100) as response:
            raw = response.read(MAX_BYTES + 1)
    else:
        raise ValueError(f"Fichier CRU-TS absent du cache local · {path.name}")
    digest = hashlib.sha256(raw).hexdigest()
    if not 0 < len(raw) <= MAX_BYTES or digest != expected:
        raise ValueError(f"Archive source CRU-TS incompatible · {path.name}")
    if not path.exists():
        folder.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
    return raw, dict(url=url, bytes=len(raw), sha256=digest)


def season(year: int, south: bool, span: int = 7) -> slice:
    first = (year - 1981) * 12 + (-3 if south else 3)
    return slice(first, first + span)


def supported(stations: Ints, south: Mask, var: str) -> Mask:
    """Require a contributing station for every month used in any crop profile."""
    if stations.shape != (MONTHS, len(south)):
        raise ValueError("Calendrier de stations incomplet.")
    if var == "pre":
        return np.asarray(stations[12:].min(axis=0) > 0, dtype=np.bool_)
    valid = np.ones_like(south)
    for year in YEARS:
        valid &= (
            np.where(
                south,
                stations[season(year, True)].min(axis=0),
                stations[season(year, False)].min(axis=0),
            )
            > 0
        )
    return valid


def aggregate(
    observations: Ints, keep: Mask, land: Mask, var: str
) -> dict[str, NDArray[np.float32]]:
    """Area-weighted means on the same supported pixels for all 44 seasons."""
    y, x = np.nonzero(land)
    south = y < 180
    cells = (89 - y // 4) * 180 + x // 4
    edges = np.deg2rad(np.linspace(-90, 90, 361))
    # Common spherical constants cancel in the weighted average.
    weights = np.diff(np.sin(edges))[y] * keep
    size = 90 * 180
    sums = np.bincount(cells, weights=weights, minlength=size)
    denom = np.where(sums > 0, sums, np.nan)
    days = np.array([calendar.monthrange(1981 + i // 12, 1 + i % 12)[1] for i in range(MONTHS)])
    layers = {"rain": 12} if var == "pre" else {"long": 7, "short": 4}
    result = {}
    for key, span in layers.items():
        field = np.empty((len(YEARS), *grid.SHAPE), dtype="<f4")
        for k, year in enumerate(YEARS):
            if key == "rain":
                month = 12 * (year - 1981)
                row = observations[month : month + 12].sum(axis=0) / 10
            else:
                north = season(year, False, span)
                southern = season(year, True, span)
                row = (
                    np.where(
                        south,
                        np.average(observations[southern], axis=0, weights=days[southern]),
                        np.average(observations[north], axis=0, weights=days[north]),
                    )
                    / 10
                )
            totals = np.bincount(cells, weights=weights * row, minlength=size)
            field[k] = (totals / denom).reshape(grid.SHAPE)
        result[key] = field
    return result


def encode(layers: Data, files: list[Data]) -> dict[str, bytes]:
    members = {}
    checks = {}
    for key in ("support", *grid.LAYERS):
        buffer = io.BytesIO()
        np.save(buffer, layers[key], allow_pickle=False)
        raw = buffer.getvalue()
        members[key + ".npy"] = raw
        checks[key] = hashlib.sha256(raw).hexdigest()
    info = dict(
        schema=1,
        source=grid.SOURCE,
        url=grid.URL,
        attribution="Climatic Research Unit, University of East Anglia",
        reference="Harris, Osborn, Jones & Lister (2020) · https://doi.org/10.1038/s41597-020-0453-3",
        license="ODbL 1.0 · https://opendatacommons.org/licenses/odbl/1.0/",
        contents="DbCL 1.0 · https://opendatacommons.org/licenses/dbcl/1.0/",
        years=list(YEARS),
        grid="CRU-TS 0,5° → 2° · WGS84 · nord vers sud, ouest vers est",
        support="0 hors emprise · 1 terre écartée · 2 terre retenue",
        area="km² · somme des surfaces sphériques des pixels retenus · rayon de 6 371,0088 km",
        quality=(
            "Au moins une station contributrice par pixel de 0,5° pour chaque mois de pluie "
            "et chaque mois de température des saisons longues, pendant les 44 campagnes."
        ),
        limitations=(
            "Champs interpolés. Les stations contributrices peuvent changer et être distantes. "
            "La sélection écarte davantage les régions peu instrumentées. "
            "Les mailles côtières et partielles ne représentent que les pixels retenus."
        ),
        variables=dict(
            rain="mm/an · année civile",
            long="°C · avril à octobre au nord, octobre à avril au sud",
            short="°C · avril à juillet au nord, octobre à janvier au sud",
        ),
        files=files,
        sha256=checks,
    )
    members["sources.json"] = json.dumps(info, ensure_ascii=False, sort_keys=True).encode()
    return members


def build(folder: Path, expected: dict[str, str], collect: bool = False) -> dict[str, bytes]:
    files: list[Data] = []
    land: Mask | None = None

    def read(var: str, kind: str) -> Ints:
        nonlocal land
        series = np.empty((0, 0), dtype=np.int32)
        for start, end in grid.PERIODS:
            url = grid.source_url(var, kind, start, end)
            raw, info = acquire(folder, url, collect, expected[url])
            files.append(info)
            pixels, rows = decode(raw, (end - start + 1) * 12, kind, var)
            if land is None:
                land = pixels
            if not np.array_equal(land, pixels):
                raise ValueError("Changement de masque terrestre entre les fichiers CRU-TS.")
            if start == 1981:
                series = np.empty((MONTHS, rows.shape[1]), dtype=np.int32)
            pos = (start - 1981) * 12
            series[pos : pos + len(rows)] = rows
        return series

    stations = read("pre", "stn")
    if land is None:
        raise ValueError("Aucune archive CRU-TS.")
    south = np.nonzero(land)[0] < 180
    keep = supported(stations, south, "pre")
    del stations
    keep &= supported(read("tmp", "stn"), south, "tmp")
    support = land.astype(np.uint8)
    support[land] += keep
    layers: Data = {"support": support[::-1].copy()}
    for var in ("pre", "tmp"):
        layers.update(aggregate(read(var, "dat"), keep, land, var))
    by_url = {file["url"]: file for file in files}
    return encode(layers, [by_url[url] for url in grid.sources()])


def save(members: dict[str, bytes], dest: Path) -> None:
    with tempfile.TemporaryDirectory(dir=dest.parent) as temp:
        path = Path(temp) / "earth_grid.zip"
        with ZipFile(path, "w") as archive:
            for name, blob in members.items():
                archive.writestr(ZipInfo(name), blob, compress_type=ZIP_DEFLATED)
        grid.load(path)
        path.replace(dest)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--cache", type=Path, help="Recalculer depuis les vingt fichiers ASCII.")
    cli.add_argument("--collect", action="store_true", help="Télécharger les sources manquantes.")
    cli.add_argument("--output", type=Path, help="Écrire une copie de la grille recalculée.")
    args = cli.parse_args()
    if (args.collect or args.output) and not args.cache:
        cli.error("--collect et --output requièrent --cache.")
    data = grid.load()
    if args.cache:
        digests = {item["url"]: item["sha256"] for item in data["meta"]["files"]}
        result = build(args.cache, digests, args.collect)
        with ZipFile(grid.SNAPSHOT) as snapshot:
            if any(raw != snapshot.read(name) for name, raw in result.items()):
                raise ValueError("Écart avec l’édition de référence.")
        if args.output:
            save(result, args.output)
    print(
        f"{grid.SOURCE} · {np.count_nonzero(data['area'])} mailles · {data['area'].sum():.0f} km²"
    )
