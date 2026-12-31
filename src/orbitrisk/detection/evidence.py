"""Render aligned crops only from the exact cached tiles of a municipal survey."""

import hashlib
import json
from typing import Any

import numpy as np
from numpy.typing import NDArray
from rasterio.io import MemoryFile

from orbitrisk.detection.grid import Core
from orbitrisk.detection.imagery import ROOT


def digest(data: Any) -> str:
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def signature(info: dict[str, Any], year: int, core: Core, blobs: list[bytes]) -> str:
    return digest(
        [info[k] for k in ("version", "method", "training", "sklearn")]
        + [year, core.key, [hashlib.sha256(blob).hexdigest() for blob in blobs]]
    )


def crops_for(result: dict[str, Any], track_id: str) -> NDArray[np.uint8]:
    pair = next(
        (p for p in result["comparisons"] if track_id.startswith(f"{p['start']}-{p['end']}-")), None
    )
    if not pair:
        raise KeyError(track_id)
    track = next((f for f in pair["features"] if f["id"] == track_id), None)
    if not track:
        raise KeyError(track_id)
    props = track["properties"]
    anchor = next(
        f["properties"]
        for f in props["before"] + props["after"]
        if f["geometry"] == track["geometry"]
    )
    x, y, w, h = anchor["box"]
    left, top = round(x + w / 2) - 96, round(y + h / 2) - 96
    core = Core(*map(int, anchor["block"].split("-")))
    crops = np.zeros((3, 192, 384), dtype=np.uint8)
    for side, year in enumerate((pair["start"], pair["end"])):
        blobs = [(ROOT / str(year) / f"{tx}-{ty}.jpg").read_bytes() for tx, ty in core.tiles()]
        if signature(result, year, core, blobs) != result["signatures"][str(year)][core.key]:
            raise ValueError("Source imagery changed")
        for i, blob in enumerate(blobs):
            row, col = divmod(i, core.w + 2)
            dx, dy = col * 256 - left, row * 256 - top
            x0, y0 = max(dx, 0), max(dy, 0)
            x1, y1 = min(dx + 256, 192), min(dy + 256, 192)
            if x1 <= x0 or y1 <= y0:
                continue
            with MemoryFile(blob) as mem, mem.open() as src:
                crops[:, y0:y1, side * 192 + x0 : side * 192 + x1] = src.read()[
                    :, y0 - dy : y1 - dy, x0 - dx : x1 - dx
                ]
    return crops


def evidence(result: dict[str, Any], track_id: str) -> bytes:
    crops = crops_for(result, track_id)
    with MemoryFile() as mem:
        with mem.open(driver="PNG", width=384, height=192, count=3, dtype="uint8") as out:
            out.write(crops)
        return bytes(mem.read())
