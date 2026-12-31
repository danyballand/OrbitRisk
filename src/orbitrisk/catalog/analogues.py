"""Built-in station sample and portable annual point observations."""

import csv
import hashlib
import io
import json
import math
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from orbitrisk.timeseries.analogues import Criterion, Model, Period, Site

FILE = Path(__file__).with_name("meteo_france.json")
HEAD = ["id", "name", "lat", "lon", "year"]
FIELD = re.compile(r"([a-zA-Z][a-zA-Z0-9_]{0,39})(?: \[([^\[\]\r\n]{1,15})\])?")


@dataclass
class Catalog:
    sites: list[Site]
    metrics: dict[str, dict[str, str]]
    metadata: dict[str, Any]
    default: Model

    def describe(self) -> dict[str, Any]:
        years = [y for s in self.sites for y in s.annual]
        return dict(
            **self.metadata,
            metrics=self.metrics,
            start=min(years),
            end=max(years),
            sites=[
                dict(**s.location(), start=min(s.annual), end=max(s.annual)) for s in self.sites
            ],
        )


@lru_cache(maxsize=1)
def stations() -> Catalog:
    raw = FILE.read_bytes()
    data = json.loads(raw)
    sites = [
        Site(
            s["id"],
            s["name"],
            s["lat"],
            s["lon"],
            {r["year"]: {k: v for k, v in r.items() if k != "year"} for r in s["annual"]},
        )
        for s in data.pop("sites")
    ]
    return Catalog(
        sites,
        dict(
            winkler=dict(label="Indice de Winkler", unit="°C·j"),
            hot=dict(label="Jours ≥ 30 °C", unit="j"),
            frost=dict(label="Gel en avril et mai", unit="j"),
            rain=dict(label="Pluie cumulée", unit="mm"),
        ),
        dict(**data, sha256=hashlib.sha256(raw).hexdigest()),
        Model(
            reference="51230002",
            baseline=Period(start=1961, end=1990),
            period=Period(start=1991, end=2020),
            criteria=[
                Criterion(key=k, weight=25, tolerance=t)
                for k, t in (("winkler", 400), ("hot", 15), ("frost", 4), ("rain", 200))
            ],
        ),
    )


def number(text: str, limit: float) -> float:
    value = float(text.replace(",", "."))
    if not math.isfinite(value) or abs(value) > limit:
        raise ValueError("Nombre hors limites.")
    return value


def parse_csv(content: str) -> Catalog:
    """Parse CSV with numeric columns such as rain [mm] and one row per site/year."""
    stream = io.StringIO(content.lstrip("\ufeff"), newline="")
    delimiter = ";" if ";" in stream.readline() else ","
    stream.seek(0)
    reader = csv.reader(stream, delimiter=delimiter, strict=True)
    header = [s.strip() for s in next(reader, [])]
    if header[:5] != HEAD or not 6 <= len(header) <= 17:
        raise ValueError("En-tête attendu « id,name,lat,lon,year » puis 1 à 12 indicateurs.")
    metrics = {}
    for column in header[5:]:
        match = FIELD.fullmatch(column)
        if not match or match[1] in HEAD or match[1] in metrics:
            raise ValueError("Indicateur invalide ou dupliqué. Exemple possible « pluie [mm] ».")
        key, unit = match.groups()
        metrics[key] = dict(label=key.replace("_", " "), unit=unit or "")
    sites: dict[str, Site] = {}
    for record in reader:
        if not record:
            continue
        line = f"Ligne {reader.line_num}"
        if len(record) != len(header):
            raise ValueError(f"{line} · Nombre de colonnes incorrect.")
        code, name, lat, lon, year, *cells = (s.strip() for s in record)
        if not re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_–.-]{0,59}", code) or not 1 <= len(name) <= 80:
            raise ValueError(f"{line} · Identifiant ou nom invalide.")
        try:
            y = int(year)
            if not 1800 <= y <= 2200:
                raise ValueError
            candidate = Site(code, name, number(lat, 90), number(lon, 180), {})
            values = {k: number(v, 1e12) for k, v in zip(metrics, cells, strict=True) if v}
        except ValueError as exc:
            raise ValueError(f"{line} · Coordonnées, année ou mesure invalides.") from exc
        site = sites.setdefault(code, candidate)
        if len(sites) > 200 or reader.line_num > 20001:
            raise ValueError("Maximum de 200 sites et 20 000 lignes par import.")
        if candidate.location() != site.location() or y in site.annual:
            raise ValueError(f"{line} · Site incohérent ou année en double.")
        site.annual[y] = values
    if len(sites) < 2:
        raise ValueError("Il faut au moins deux sites.")
    items = list(sites.values())
    rules = []
    for k in metrics:
        observed = [a[k] for s in items for a in s.annual.values() if k in a]
        if not observed:
            raise ValueError(f"Aucune mesure pour {k}.")
        spread = max(observed) - min(observed)
        rules.append(Criterion(key=k, weight=25, tolerance=min(1e12, max(1e-9, spread or 1))))
    complete = {
        s.id: sorted(y for y, row in s.annual.items() if len(row) == len(metrics)) for s in items
    }
    valid = [s for s in items if complete[s.id]]
    if not valid:
        raise ValueError("Aucune année complète pour ces indicateurs.")
    first = valid[0]
    years = complete[first.id]
    candidates = [y for s in items if s != first for y in complete[s.id]]
    last = max(candidates, default=years[-1])
    return Catalog(
        items,
        metrics,
        dict(source="CSV importé", sha256=hashlib.sha256(content.encode()).hexdigest()),
        Model(
            reference=first.id,
            baseline=Period(start=years[0], end=years[0]),
            period=Period(start=last, end=last),
            criteria=rules,
        ),
    )
