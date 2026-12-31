"""Compare observed profiles with an earlier site or explicit target intervals."""

from dataclasses import dataclass
from math import fsum
from statistics import fmean
from typing import Annotated, Any, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

Number = Annotated[float, Field(strict=True, ge=-1e12, le=1e12, allow_inf_nan=False)]
Year = Annotated[int, Field(strict=True, ge=1800, le=2200)]


class Parameters(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Period(Parameters):
    start: Year
    end: Year

    @model_validator(mode="after")
    def increasing(self) -> Self:
        if self.end < self.start:
            raise ValueError("La fin de période précède son début.")
        return self

    def years(self) -> range:
        return range(self.start, self.end + 1)


class Criterion(Parameters):
    key: str = Field(pattern=r"^[a-zA-Z][a-zA-Z0-9_]{0,39}$")
    weight: Annotated[int, Field(strict=True, ge=0, le=100)]
    tolerance: Annotated[Number, Field(ge=1e-9)]
    low: Number | None = None
    high: Number | None = None


class Model(Parameters):
    reference: str | None = Field(max_length=60)
    baseline: Period
    period: Period
    criteria: list[Criterion] = Field(min_length=1, max_length=12)

    @model_validator(mode="after")
    def check_rules(self) -> Self:
        if len({c.key for c in self.criteria}) != len(self.criteria):
            raise ValueError("Critère en double.")
        if not any(c.weight for c in self.criteria):
            raise ValueError("Activez au moins un critère.")
        for c in self.criteria:
            if self.reference is None:
                if c.weight and (c.low is None or c.high is None or c.low > c.high):
                    raise ValueError("Intervalle cible manquant ou inversé.")
            elif c.low is not None or c.high is not None:
                raise ValueError("Choisissez une référence ou des intervalles.")
        return self


@dataclass
class Site:
    id: str
    name: str
    lat: float
    lon: float
    annual: dict[int, dict[str, float]]

    def location(self) -> dict[str, Any]:
        return dict(id=self.id, name=self.name, lat=self.lat, lon=self.lon)


def observations(site: Site, period: Period, rules: list[Criterion]) -> list[dict[str, Any]]:
    """Keep only seasons where all enabled measurements were recorded together."""
    data = []
    for year in period.years():
        row = site.annual.get(year, {})
        if all(c.key in row for c in rules):
            data.append(dict(year=year, values={c.key: row[c.key] for c in rules}))
    return data


def ranks(scores: list[float]) -> list[int]:
    positions: dict[float, int] = {}
    for i, score in enumerate(sorted(scores, reverse=True), 1):
        positions.setdefault(score, i)
    return [positions[x] for x in scores]


def compare(sites: list[Site], model: Model) -> dict[str, Any]:
    rules = [c for c in model.criteria if c.weight]
    weights = sum(c.weight for c in rules)
    reference = next((s for s in sites if s.id == model.reference), None)
    targets: dict[str, tuple[float, float]] = {}
    if model.reference is not None:
        if reference is None:
            raise ValueError("Référence inconnue.")
        base = observations(reference, model.baseline, rules)
        expected = len(model.baseline.years())
        if len(base) != expected:
            raise ValueError(
                f"Référence incomplète · {len(base)}/{expected} années valides. "
                "Adaptez la période ou les critères."
            )
        for c in rules:
            mean = fmean(y["values"][c.key] for y in base)
            targets[c.key] = (mean, mean)
    else:
        for c in rules:
            assert c.low is not None and c.high is not None
            targets[c.key] = (c.low, c.high)

    rows = []
    excluded = []
    for site in sites:
        if site is reference:
            continue
        series = observations(site, model.period, rules)
        if len(series) != len(model.period.years()):
            seen = {y["year"] for y in series}
            excluded.append(
                dict(**site.location(), missing=[y for y in model.period.years() if y not in seen])
            )
            continue
        breakdown = {}
        for c in rules:
            values = [y["values"][c.key] for y in series]
            mean = fmean(values)
            lo, hi = targets[c.key]
            delta = mean - min(hi, max(lo, mean))
            fit = 1 - min(1.0, abs(delta) / c.tolerance)
            share = 100 * c.weight / weights
            breakdown[c.key] = dict(
                mean=mean,
                delta=delta,
                points=share * fit,
                loss=share * (1 - fit),
                at_least=sum(v >= lo for v in values),
                within=sum(lo <= v <= hi for v in values),
            )
        score = round(fsum(d["points"] for d in breakdown.values()), 6)
        rows.append(dict(**site.location(), score=score, details=breakdown, series=series))
    rows.sort(key=lambda r: (-r["score"], r["id"]))
    for row, rank in zip(rows, ranks([r["score"] for r in rows]), strict=True):
        row["rank"] = rank
    # Keep the cohort fixed when testing how one criterion changed the ranking.
    if len(rules) > 1:
        for omitted in rules:
            scores = [
                round(
                    fsum(r["details"][c.key]["points"] for c in rules if c != omitted)
                    * weights
                    / (weights - omitted.weight),
                    6,
                )
                for r in rows
            ]
            for row, rank in zip(rows, ranks(scores), strict=True):
                row["details"][omitted.key]["rank_without"] = rank
    return dict(targets=targets, rows=rows, excluded=excluded)
