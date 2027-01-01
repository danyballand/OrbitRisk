"""Frozen SYNOP editions and separate 21 and 00 UTC rain totals for monthly forecasts."""

import argparse
from datetime import UTC, datetime
from typing import Any

from orbitrisk.catalog import coverage_weather as network
from orbitrisk.catalog import dated_weather as may
from orbitrisk.catalog import spring_weather as spring

Data = dict[str, Any]
MONTHS = (3, 4, 5, 6)
# HTTP Last-Modified in UTC and SHA-256 of each June edition.
JUNE = {
    2014: (
        "2015-03-03T13:07:42+00:00",
        "63a72b8f5a9f397d716ec91bb9a805e3251f48cddfed6867b453518fb4ab8561",
    ),
    2015: (
        "2015-11-12T08:42:05+00:00",
        "9e9f3ace919471dde630db02fd221b051eed58886cdff69b46817f3198a690c1",
    ),
    2016: (
        "2016-06-30T21:10:15+00:00",
        "40236f9fe456b40348fb6a0a9ec0498dfc18be8cd455c9ed8b752f5483a7be40",
    ),
    2017: (
        "2017-06-30T21:10:11+00:00",
        "eb1dfcfab4dbda81dce5407be430945c72e52a1c74392239fbd001edd2c38412",
    ),
    2018: (
        "2018-06-30T21:10:08+00:00",
        "b3aa304cd85afa03251b5b0049ad1cb9951af19e242ca3d300e339d5ae502a07",
    ),
    2019: (
        "2019-06-30T21:10:10+00:00",
        "c0dd3bea53238515661bacc5070585c30ca316a0ade73e33231ffbb179deebe0",
    ),
    2020: (
        "2020-06-30T21:10:10+00:00",
        "f4f66a82112adbb4229879a7a1af7c402ab7b51128b582bdc8d05ac438f64d95",
    ),
    2021: (
        "2021-06-30T21:10:14+00:00",
        "1c688b4f5687a376df69f6f5ebd36a474309fba8a2132e8a3d666290b1cee786",
    ),
    2022: (
        "2022-06-30T21:10:16+00:00",
        "36aeccf7e8295893ebd8acee2a0bfc4166bc7f5c529ea69ca79141231ae6df79",
    ),
    2023: (
        "2023-06-30T21:10:20+00:00",
        "70f7c9f6bac9b6841eca7e9e0a36c6e7119b4a07edea6845ab86dc90a3751c22",
    ),
    2024: (
        "2024-06-30T21:10:04+00:00",
        "15492f8a69adda8cc5aedfe59431092fae7e4d1383127c225a2b2ae4ee31b4e0",
    ),
    2025: (
        "2025-06-30T21:10:04+00:00",
        "4d988f7d896d3670bead9c8c7538d4935d85121d189e53d9e394ec85fa582cd1",
    ),
}


def _read(year: int, month: int, *, fetch: bool = False) -> tuple[bytes, Data]:
    if month == 6:
        return network._read_pinned(year, month, *JUNE[year], fetch=fetch)
    return network._read(year, month, fetch=fetch)


def _year(year: int) -> dict[str, Data]:
    series: dict[str, spring.Series] = {station: {} for station in may.STATIONS}
    sources = {}
    duplicates = {}
    for m in MONTHS:
        raw, sources[m] = _read(year, m)
        if (year, m) in ((2015, 3), (2016, 5)):
            raw, duplicates[m] = network._deduplicate(raw)
        spring._parse(raw, year, m, series)
    result = {}
    for station, (name, lon, lat) in may.STATIONS.items():
        months = []
        for m in MONTHS:
            row = spring._month(series[station], year, m, last_month=m)
            row["source"] = sources[m]
            row["available"] = max(network.STATION_AVAILABLE, sources[m]["available"])
            if m < MONTHS[-1]:
                # Recompute the optimum tiling of totals. The extra 00 UTC report can
                # close a gap in earlier hours via a longer total, not just add rr3.
                row["through_midnight"] = spring._rain(
                    series[station], datetime(year, m, 1, tzinfo=UTC), row["rain_slots"] + 1
                )
            if m in duplicates and station in duplicates[m]:
                row["duplicates_dropped_fields"] = duplicates[m][station]
            months.append(row)
        result[f"{station}-{year}"] = dict(
            station=station,
            year=year,
            months=months,
            station_name=name,
            lon=lon,
            lat=lat,
            station_url=f"{may.ISD}{station}0-99999-2018.gz",
            station_available=network.STATION_AVAILABLE,
        )
    return result


def observations() -> dict[str, Data]:
    """Parse 48 pinned monthly archives from the local cache only."""
    return {key: row for year in network.YEARS for key, row in _year(year).items()}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--verify", action="store_true", help="Vérifier les observations hors ligne.")
    if not cli.parse_args().verify:
        for y in network.YEARS:
            for month in MONTHS:
                _read(y, month, fetch=True)
    print(f"{len(observations())} séries de mars à juin")
