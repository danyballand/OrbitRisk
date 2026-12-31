"""Non-overlapping WMTS cores with one tile of context on each side."""

from collections.abc import Iterator
from dataclasses import dataclass
from math import ceil, floor

from shapely.geometry import box
from shapely.geometry.base import BaseGeometry

from orbitrisk.detection.imagery import ORIGIN, PITCH, SIZE

SPAN = PITCH * 256


@dataclass(frozen=True)
class Core:
    x: int
    y: int
    w: int
    h: int

    @property
    def key(self) -> str:
        return f"{self.x}-{self.y}-{self.w}-{self.h}"

    def tiles(self) -> Iterator[tuple[int, int]]:
        for y in range(self.y - 1, self.y + self.h + 1):
            for x in range(self.x - 1, self.x + self.w + 1):
                yield x, y

    def extent(self) -> BaseGeometry:
        left, top = self.x * SPAN - ORIGIN, ORIGIN - self.y * SPAN
        # Use the same multiplication on either side of every seam.
        return box(left, ORIGIN - (self.y + self.h) * SPAN, (self.x + self.w) * SPAN - ORIGIN, top)

    def owns(self, rect: list[float]) -> bool:
        x, y, w, h = rect
        return 256 <= x + w / 2 < (1 + self.w) * 256 and 256 <= y + h / 2 < (1 + self.h) * 256


def plan(geom: BaseGeometry) -> list[Core]:
    west, south, east, north = geom.bounds
    right = ceil((ORIGIN + east) / SPAN)
    bottom = ceil((ORIGIN - south) / SPAN)
    cores = []
    for y in range(floor((ORIGIN - north) / SPAN), bottom, SIZE):
        for x in range(floor((ORIGIN + west) / SPAN), right, SIZE):
            core = Core(x, y, min(SIZE, right - x), min(SIZE, bottom - y))
            if geom.intersection(core.extent()).area > 0:
                cores.append(core)
    return cores
