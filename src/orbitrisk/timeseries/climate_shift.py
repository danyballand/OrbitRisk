"""Reapply the four Atlas climate profiles to complete, fixed monthly time series."""

import calendar
import math
from statistics import fmean
from typing import Any

Data = dict[str, Any]
START = 1981
END = 2025
# A full October–April southern season needs three months from the previous year.
YEARS = tuple(range(START + 1, END + 1))
SPAN = 10
BASELINE = (YEARS[0], YEARS[SPAN - 1])
RECENT = (YEARS[-SPAN], YEARS[-1])
METRICS = ("temp", "rain", "hot", "soil", "score", "score50", "score90")
# Same initial parameters and scoring function as web/src/atlasData.ts.
PROFILES: dict[str, Data] = {
    "pinot": dict(
        title="Vigne · pinot noir", season="long", low=14, high=16, dry=700, wet=850, weight=70
    ),
    "wine": dict(
        title="Vigne · plage large", season="long", low=13, high=21, dry=700, wet=850, weight=70
    ),
    "potato": dict(
        title="Pomme de terre", season="short", low=15, high=20, dry=500, wet=800, weight=70
    ),
    "carrot": dict(title="Carotte", season="short", low=15, high=24, dry=600, wet=1200, weight=70),
}


def validate(monthly: list[Data]) -> None:
    """Reject gaps, duplicate months, fills and invalid units; never interpolate."""
    expected = [(y, m) for y in range(START, END + 1) for m in range(1, 13)]
    if [(r["year"], r["month"]) for r in monthly] != expected:
        raise ValueError("Série mensuelle incomplète ou décalée.")
    for row in monthly:
        if (
            any(type(row[k]) is not int for k in ("year", "month", "hot"))
            or any(
                type(row[k]) not in (int, float) or not math.isfinite(row[k])
                for k in ("temp", "rain", "soil")
            )
            or not -100 <= row["temp"] <= 100
            or not 0 <= row["soil"] <= 1
            or row["rain"] < 0
            or not 0 <= row["hot"] <= calendar.monthrange(row["year"], row["month"])[1]
        ):
            raise ValueError("Mesure mensuelle incorrecte.")


def score(temp: float, rain: float, profile: Data, weight: int) -> float:
    temperature = max(profile["low"] - temp, temp - profile["high"], 0)
    precipitation = max(profile["dry"] - rain, rain - profile["wet"], 0)
    return weight * max(0, 1 - temperature / 4) + (100 - weight) * max(0, 1 - precipitation / 400)


def season(monthly: list[Data], year: int, south: bool, profile: Data) -> Data:
    """The year is that of the last month of the season. Rain uses the civil year."""
    if year not in YEARS:
        raise ValueError("Saison hors des années communes.")
    origin = (year - START) * 12
    start = origin - 3 if south else origin + 3
    obs = monthly[start : start + (7 if profile["season"] == "long" else 4)]
    days = [calendar.monthrange(t["year"], t["month"])[1] for t in obs]
    rain = math.fsum(t["rain"] for t in monthly[origin : origin + 12])

    def mean(k: str) -> float:
        return math.fsum(t[k] * d for t, d in zip(obs, days, strict=True)) / sum(days)

    temp = mean("temp")
    soil = 100 * mean("soil")
    return dict(
        year=year,
        temp=temp,
        rain=rain,
        hot=sum(t["hot"] for t in obs),
        soil=soil,
        score=score(temp, rain, profile, profile["weight"]),
        score50=score(temp, rain, profile, 50),
        score90=score(temp, rain, profile, 90),
    )


def average(window: list[Data]) -> dict[str, float]:
    if len(window) != SPAN or [r["year"] for r in window] != list(
        range(window[0]["year"], window[0]["year"] + SPAN)
    ):
        raise ValueError("Dix saisons consécutives sont nécessaires.")
    return {k: fmean(r[k] for r in window) for k in METRICS}


def evaluate(point: Data) -> Data:
    monthly = point["monthly"]
    validate(monthly)
    profiles = {}
    for key, profile in PROFILES.items():
        annual = [season(monthly, y, point["lat"] < 0, profile) for y in YEARS]
        baseline = average(annual[:SPAN])
        recent = average(annual[-SPAN:])
        profiles[key] = dict(
            annual=annual,
            baseline=baseline,
            recent=recent,
            change={k: recent[k] - baseline[k] for k in METRICS},
        )
    return {k: point[k] for k in ("id", "name", "country", "lat", "lon")} | dict(profiles=profiles)
