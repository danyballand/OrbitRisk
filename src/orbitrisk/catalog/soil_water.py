"""TerraClimate monthly soil-water storage on the training panel's fixed boundaries."""

import gzip
import hashlib
import json
import math
from functools import cache
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

from orbitrisk.catalog import harvest, training, training_weather, training_zones
from orbitrisk.timeseries.forecast import _json

SNAPSHOT = Path(__file__).with_name("soil_water.json.gz")
Data = dict[str, Any]


def decode(raw: bytes) -> Data:
    data: Data = json.loads(raw)
    if (
        data["meta"]["boundaries"] != training_zones.DIGEST
        or data["meta"]["units"]["soil_mm"] != "mm"
    ):
        raise ValueError("Édition ou unité de la réserve hydrique incompatible.")
    seen = set()
    for r in data["records"]:
        key = (r["department"], r["year"], r["month"])
        value, fraction = r["soil_mm"], r["coverage"]
        if (
            key in seen
            or key[0] not in harvest.DEPARTMENTS
            or type(key[1]) is not int
            or key[1] not in training.YEARS
            or type(key[2]) is not int
            or not 1 <= key[2] <= 12
            or type(fraction) not in (int, float)
            or not 0 <= fraction <= 100
            or (value is None) != (fraction == 0)
            or (
                value is not None
                and (type(value) not in (int, float) or not math.isfinite(value) or value < 0)
            )
        ):
            raise ValueError("Mesure hydrique invalide ou dupliquée.")
        seen.add(key)
    if len(seen) != len(harvest.DEPARTMENTS) * len(training.YEARS) * 12:
        raise ValueError("Série hydrique incomplète.")
    return dict(**data, version=hashlib.sha256(raw).hexdigest())


@cache
def load() -> Data:
    return decode(gzip.decompress(SNAPSHOT.read_bytes()))


def build(output: Path = SNAPSHOT) -> None:
    data = training_weather.collect(training_zones.zones(), soil_only=True)
    data["meta"]["boundaries"] = training_zones.DIGEST
    raw = _json(data)
    decode(raw)
    with NamedTemporaryFile(dir=output.parent, delete=False) as tmp:
        tmp.write(gzip.compress(raw, mtime=0))
    Path(tmp.name).chmod(0o644)
    Path(tmp.name).replace(output)
    load.cache_clear()


if __name__ == "__main__":
    build()
