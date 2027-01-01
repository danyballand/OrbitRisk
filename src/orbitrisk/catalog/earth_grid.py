"""Fixed-footprint CRU-TS comparison grid. Runtime reads the local snapshot only."""

import hashlib
import io
import json
from functools import lru_cache
from pathlib import Path
from typing import Any
from zipfile import ZipFile

import numpy as np
from numpy.typing import NDArray

from orbitrisk.timeseries.climate_shift import YEARS

SNAPSHOT = Path(__file__).with_suffix(".zip")
SOURCE = "CRU-TS v4.10"
URL = "https://crudata.uea.ac.uk/cru/data/hrg/cru_ts_4.10/"
BASE = URL + "cruts.2604091129.v4.10/"
SHAPE = (90, 180)
LAYERS = ("long", "short", "rain")
# The release's ASCII format starts in the south. Stored arrays all start in the north.
PERIODS = ((1981, 1990), (1991, 2000), (2001, 2010), (2011, 2020), (2021, 2025))
Data = dict[str, Any]


def surface(mask: NDArray[np.bool_]) -> NDArray[np.float64]:
    """Sum source pixel areas in each 2° cell on a mean-radius sphere (km²)."""
    if mask.shape != (360, 720) or mask.dtype != np.bool_:
        raise ValueError("Masque CRU-TS incorrect.")
    edges = np.deg2rad(np.linspace(90, -90, 361))
    row = -np.diff(np.sin(edges)) * np.deg2rad(0.5) * 6371.0088**2
    blocks = (row[:, None] * mask).reshape(90, 4, 180, 4)
    return np.asarray(blocks.sum(axis=(1, 3)), dtype=np.float64)


def source_url(var: str, kind: str, start: int, end: int) -> str:
    return f"{BASE}{var}/cru_ts4.10.{start}.{end}.{var}.{kind}.gz"


def sources() -> list[str]:
    return [
        source_url(var, kind, start, end)
        for var in ("pre", "tmp")
        for kind in ("stn", "dat")
        for start, end in PERIODS
    ]


def _check(info: Data) -> None:
    if (
        info["schema"] != 1
        or info["source"] != SOURCE
        or info["years"] != list(YEARS)
        or [s["url"] for s in info["files"]] != sources()
        or any(len(bytes.fromhex(s["sha256"])) != 32 for s in info["files"])
    ):
        raise ValueError("Édition CRU-TS incompatible.")


@lru_cache(maxsize=1)
def load(snapshot: Path = SNAPSHOT) -> Data:
    """Return read-only annual arrays (year, north to south, west to east)."""
    with ZipFile(snapshot) as z:
        meta = json.loads(z.read("sources.json"))
        _check(meta)
        data = {}
        for key in ("support", *LAYERS):
            raw = z.read(key + ".npy")
            if hashlib.sha256(raw).hexdigest() != meta["sha256"][key]:
                raise ValueError("Empreinte de la grille CRU-TS incorrecte.")
            data[key] = np.load(io.BytesIO(raw), allow_pickle=False)
    support = data.pop("support")
    if support.dtype != np.uint8 or np.any(support > 2):
        raise ValueError("Classes du masque CRU-TS incorrectes.")
    data["mask"] = support == 2
    data["area"] = surface(data["mask"])
    data["land"] = surface(support > 0)
    valid = data["area"] > 0
    if not valid.any():
        raise ValueError("Aucune maille comparable.")
    for key in LAYERS:
        values = data[key]
        lower, upper = (0, 50000) if key == "rain" else (-100, 100)
        if (
            values.shape != (len(YEARS), *SHAPE)
            or values.dtype != np.dtype("<f4")
            or not np.isnan(values[:, ~valid]).all()
            or not ((values[:, valid] >= lower) & (values[:, valid] <= upper)).all()
        ):
            raise ValueError("Valeur ou emprise CRU-TS incompatible.")
    data["lat"] = np.arange(89.0, -90, -2)
    data["lon"] = np.arange(-179.0, 180, 2)
    for array in data.values():
        array.flags.writeable = False
    return dict(years=list(YEARS), meta=meta, **data)
