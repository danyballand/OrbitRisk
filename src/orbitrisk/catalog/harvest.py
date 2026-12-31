"""Reproducible, offline departmental records. Rebuild with python -m orbitrisk.catalog.harvest."""

import argparse
import hashlib
import json
from collections import Counter
from datetime import date
from functools import cache
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any, Literal, get_args

from pydantic import BaseModel, ConfigDict, Field, model_validator

Crop = Literal["wine", "wheat", "maize", "potato", "carrot"]
DEPARTMENTS = frozenset({f"{i:02}" for i in range(1, 96) if i != 20} | {"2A", "2B"})
SNAPSHOT = Path(__file__).with_name("harvest.json")
AGRESTE = "https://agreste.agriculture.gouv.fr/agreste-web/disaron/SAA-SeriesLongues/detail/"
CUSTOMS = "https://www.douane.gouv.fr/la-douane/opendata/mots-cles/recolte"
LABELS = {
    "wine": "Vigne · vins et moûts",
    "wheat": "Blé tendre",
    "maize": "Maïs grain",
    "potato": "Pomme de terre de consommation",
    "carrot": "Carotte",
}


class Source(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    url: str = Field(pattern=r"^https://[^\s]+$")
    sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    published: date | None = None
    status: Literal["unknown", "final", "provisional"] = "unknown"


class Observation(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True, allow_inf_nan=False)
    department: str
    crop: Crop
    year: int = Field(ge=1900, le=2100)
    area: float | None = Field(ge=0)
    production: float | None = Field(ge=0)
    source: str

    @model_validator(mode="after")
    def check_department(self) -> "Observation":
        if self.department not in DEPARTMENTS:
            raise ValueError(f"Département métropolitain inconnu : {self.department}")
        return self

    @property
    def yield_ha(self) -> float | None:
        if not self.area or self.production is None:
            return None
        return self.production / self.area


class Snapshot(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sources: dict[str, Source]
    records: list[Observation] = Field(min_length=1)

    @model_validator(mode="after")
    def check_keys(self) -> "Snapshot":
        seen = set()
        for row in self.records:
            key = (row.crop, row.department, row.year)
            if key in seen or row.source not in self.sources:
                raise ValueError(f"Doublon ou source introuvable pour {key}")
            seen.add(key)
        return self


def normalize(rows: list[dict[str, Any]]) -> Snapshot:
    sources: dict[str, Source] = {}
    records = []
    for row in rows:
        meta = Source.model_validate({k: v for k, v in row.items() if k in Source.model_fields})
        key = meta.sha256[:16]
        if sources.setdefault(key, meta) != meta:
            raise ValueError("Métadonnées incompatibles pour un même fichier.")
        records.append(
            Observation.model_validate(
                {**{k: v for k, v in row.items() if k not in Source.model_fields}, "source": key}
            )
        )
    records.sort(key=lambda r: (r.crop, r.department, r.year))
    return Snapshot(sources=sources, records=records)


def write_snapshot(data: Snapshot, output: Path) -> None:
    """One observation per line keeps statistical revisions reviewable in Git."""
    meta = {k: v.model_dump(mode="json") for k, v in data.sources.items()}
    text = (
        '{"sources":'
        + json.dumps(meta, sort_keys=True, ensure_ascii=False, indent=2)
        + ',\n"records":[\n'
    )
    text += ",\n".join(r.model_dump_json() for r in data.records) + "\n]}\n"
    Snapshot.model_validate_json(text)
    with NamedTemporaryFile("w", encoding="utf-8", dir=output.parent, delete=False) as tmp:
        tmp.write(text)
    Path(tmp.name).chmod(0o644)
    Path(tmp.name).replace(output)


@cache
def load() -> tuple[Snapshot, str]:
    raw = SNAPSHOT.read_bytes()
    return Snapshot.model_validate_json(raw), hashlib.sha256(raw).hexdigest()


def series(crop: Crop, department: str | None = None) -> dict[str, Any]:
    if department is not None and department not in DEPARTMENTS:
        raise ValueError("Code départemental invalide.")
    data, version = load()
    records = []
    sources = {}
    for r in data.records:
        if r.crop != crop or (department and r.department != department):
            continue
        records.append(
            dict(
                department=r.department,
                year=r.year,
                area=r.area,
                production=r.production,
                yield_ha=r.yield_ha,
                source=r.source,
            )
        )
        sources[r.source] = data.sources[r.source].model_dump(mode="json")
    volume = "hl" if crop == "wine" else "t"
    return dict(
        crop=crop,
        label=LABELS[crop],
        version=version,
        publisher="Douane française · DGDDI"
        if crop == "wine"
        else "Agreste · Statistique agricole annuelle",
        url=CUSTOMS if crop == "wine" else AGRESTE,
        units=dict(area="ha", production=volume, yield_ha=volume + "/ha"),
        sources=sources,
        records=records,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=SNAPSHOT)
    args = parser.parse_args()
    from orbitrisk.catalog import harvest_grain, harvest_wine

    data = normalize(harvest_wine.collect() + harvest_grain.collect())
    counts = Counter((r.crop, r.year) for r in data.records if r.yield_ha is not None)
    for crop in get_args(Crop):
        years = sorted(y for (kind, y) in counts if kind == crop)
        if not set(range(2010, 2026)).issubset(years):
            raise ValueError(f"Campagnes manquantes pour {crop}")
        print(crop, years[0], years[-1], sum(counts[crop, y] for y in years), "rendements")
    write_snapshot(data, args.output)


if __name__ == "__main__":
    main()
