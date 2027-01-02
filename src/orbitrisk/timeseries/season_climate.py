"""Station-level spring anomalies on matched days, using only editions known at issue."""

from datetime import date, timedelta
from math import fsum
from statistics import fmean
from typing import Any

from orbitrisk.catalog.coverage_weather import YEARS
from orbitrisk.catalog.preharvest import Archive
from orbitrisk.timeseries import dated, preharvest, wine_hazards

Data = dict[str, Any]
COLUMNS = ["temp_anomaly_c", "rain_anomaly_mm", "frost_anomaly_days", "dry_anomaly_days"]
MIN_SEASONS = 3


def _compare(current: Data, past: Data) -> Data:
    """The two series have already passed the same calendar and completeness checks."""
    pairs = list(zip(current["days"], past["days"], strict=True))
    temps = [(a, b) for a, b in pairs if a["tmin_c"] is not None and b["tmin_c"] is not None]
    rain = [
        (a["rain_mm"], b["rain_mm"])
        for a, b in pairs
        if a["rain_mm"] is not None and b["rain_mm"] is not None
    ]
    return dict(
        year=past["year"],
        available=past["available"],
        temp_days=len(temps),
        rain_days=len(rain),
        temp_anomaly_c=fmean(
            ((a["tmin_c"] + a["tmax_c"]) - (b["tmin_c"] + b["tmax_c"])) / 2 for a, b in temps
        ),
        rain_anomaly_mm=fsum(a - b for a, b in rain),
        frost_anomaly_days=sum((a["tmin_c"] < 0) - (b["tmin_c"] < 0) for a, b in temps),
        dry_anomaly_days=sum(
            (a < wine_hazards.DRY_MM) - (b < wine_hazards.DRY_MM) for a, b in rain
        ),
    )


class Climate:
    """Reuse validated windows and pairwise contrasts within one fixed archive."""

    def __init__(self, archive: Archive) -> None:
        self.archive = archive
        self._windows: dict[tuple[str, int, int], Data | None] = {}
        self._pairs: dict[tuple[str, int, int, int], Data] = {}

    def _window(self, code: str, station: str, year: int, cutoff: date) -> Data | None:
        raw = self.archive.raw(code, year, cutoff.month)
        key = station, year, cutoff.month
        if (raw["station"], raw["year"], raw["horizon"]) != key:
            raise ValueError("Station, année ou échéance SYNOP incohérente.")
        through = date(year, cutoff.month - 1, 1) - timedelta(days=1)
        # Recheck publication even if a later issue already used the same window.
        if not dated.known(raw.get("available"), through, cutoff):
            return None
        if key not in self._windows:
            checked = preharvest.weather(raw, cutoff)
            self._windows[key] = checked | {"days": raw["days"], "year": year} if checked else None
        return self._windows[key]

    def features(self, code: str, year: int, cutoff: date) -> Data | None:
        """Compare a campaign to earlier springs visible at the requested issue or fit date."""
        if (
            cutoff.day != 1
            or cutoff.month not in preharvest.MONTHS
            or type(year) is not int
            or year not in YEARS
            or year > cutoff.year
            or code not in self.archive.sites
        ):
            raise ValueError("Département, campagne ou échéance météo incompatible.")
        if year < YEARS[0] + MIN_SEASONS:
            return None

        station = self.archive.sites[code]["station"]
        current = self._window(code, station, year, cutoff)
        if current is None:
            return None
        comparisons = []
        for prior in range(YEARS[0], year):
            past = self._window(code, station, prior, cutoff)
            if past is None:
                continue
            key = station, year, cutoff.month, prior
            if key not in self._pairs:
                self._pairs[key] = _compare(current, past)
            comparisons.append(self._pairs[key].copy())
        if len(comparisons) < MIN_SEASONS:
            return None

        return dict(
            x={k: fmean(v[k] for v in comparisons) for k in COLUMNS},
            water=current["x"].copy(),
            station=station,
            through=current["through"],
            rain_through=current["days"][-2]["date"],
            temp_pct=current["temp_pct"],
            rain_pct=current["rain_pct"],
            years=[v["year"] for v in comparisons],
            available=max(current["available"], *(v["available"] for v in comparisons)),
            current_available=current["available"],
            comparisons=comparisons,
        )
