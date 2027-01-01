"""Preserve forecast cutoffs when the station locations predate their publication."""

import json
from datetime import date
from zipfile import ZipFile

import pytest

from orbitrisk.catalog import network_history as history
from orbitrisk.catalog import wine_calendar, wine_risks
from orbitrisk.timeseries import fields
from orbitrisk.timeseries import wine_calendar as calendar
from orbitrisk.timeseries import wine_risks as original


@pytest.fixture(scope="module")
def network():
    folds, reference = history.build()
    stations = {s["code"]: s["station"] for s in reference["sites"]}
    with ZipFile(wine_risks.SNAPSHOT) as z:
        features = json.loads(z.read("features.json"))
    samples = {(s, int(y), int(h)): r for k, r in features.items() for s, y, h in [k.split("-")]}
    return folds, reference, samples, stations


def test_retroactive_station_choice_does_not_change_weather_measurements():
    with ZipFile(wine_calendar.SNAPSHOT) as z:
        weather = json.loads(z.read("weather.json"))
    for source in weather.values():
        station, year = source["station"], source["year"]
        if year not in history.EARLY:
            continue
        cutoff = date(year, 7, 1)
        unavailable = calendar.project(weather, station, year, cutoff)
        assert unavailable["reason"] and unavailable["available"] == "2020-12-05"
        projected = history._project(weather, station, year, cutoff)
        assert projected["available"] == f"{year}-05-31"
        after = calendar.project(weather, station, year, date(2021, 7, 1))
        assert projected["x"] == after["features"]
        assert projected["reason"] == after["reason"]
    # A late edition of the actual readings must not be hidden by that exception.
    source = weather["07510-2020"]["months"][2]
    source["source"]["available"] = "2020-07-01"
    with pytest.raises(ValueError, match="Éditions"):
        history._project(weather, "07510", 2020, date(2020, 7, 1))


def test_no_2018_training_and_no_untested_changes_to_published_folds(network):
    folds, ref, samples, stations = network
    assert ref["years"] == list(range(2018, 2026)) and ref["horizons"] == [7]
    assert len(ref["sites"]) == 96 and len(folds) == 86
    assert not any(f["as_of"] == "2018-07-01" for f in folds)
    for site in ref["sites"]:
        assert [s["year"] for s in site["seasons"]] == ref["years"]
        assert all(
            len(s["issues"]) == 1 and s["issues"][0]["horizon"] == 7 for s in site["seasons"]
        )
        issue = site["seasons"][0]["issues"][0]
        assert issue["area_ha"] is None and "2019" in issue["reason"]
    assert any(site["seasons"][0]["actual"] == 1 for site in ref["sites"])
    with ZipFile(wine_calendar.SNAPSHOT) as z:
        dated = [f for f in json.loads(z.read("weather_folds.json")) if f["horizon"] == 7]
    assert folds[24:] == dated
    for fold in dated:
        assert history.prepare(fold, samples, stations) == original.prepare(fold, samples, stations)


def test_earlier_cohorts_retain_version_region_station_and_completeness_guards(network):
    folds, ref, samples, stations = network
    issued = set()
    shared = 0
    for fold in folds[:24]:
        cutoff, region = fold["as_of"], fold["region"]
        assert cutoff < fold["station_available"] == "2020-12-05"
        year = int(cutoff[:4])
        accepted, skipped, _, excluded = history.prepare(fold, samples, stations)
        assert excluded == {s for c, s in stations.items() if fields.REGIONS[c] == region}
        for row in accepted["train"] + accepted["test"]:
            assert row["available"] < cutoff
            sample = samples[row["station"], row["year"], 7]
            assert min(sample["rain_pct"], sample["temp_pct"]) >= 95
            assert row["x"]["peak5_mm"] == sample["observed"]["x"]["peak5_mm"]
        for row in accepted["train"]:
            assert fields.REGIONS[row["department"]] != region and row["station"] not in excluded
            assert 2014 <= row["year"] <= year - 2 and row["y"] in (0, 1)
            assert row["available"] >= ("2019-06-13" if row["year"] == 2018 else "2019-03-28")
        for row in accepted["test"]:
            assert "y" not in row and row["year"] == year
            assert fields.REGIONS[row["department"]] == region and row["station"] in excluded
            issued.add((row["department"], year))
        shared += sum("partagée" in s["reason"] for s in skipped["train"])
    assert shared > 0
    for y, count, n in ((2019, 74, 66), (2020, 71, 61)):
        rows = {
            s["code"]: r
            for s in ref["sites"]
            for r in s["seasons"]
            if r["year"] == y and r["issues"][0]["reason"] is None
        }
        assert set(rows) == {c for c, year in issued if year == y}
        assert len(rows) == count and sum(r["actual"] is not None for r in rows.values()) == n


def test_no_future_inputs_in_early_folds(network):
    folds, _, samples, stations = network
    f = folds[0]
    for part, change in (
        ("train", {"available": f["as_of"]}),
        ("test", {"actual": 0}),
        ("test", {"available": "2020-12-05"}),
    ):
        corrupted = f | {part: [f[part][0] | change, *f[part][1:]]}
        with pytest.raises(ValueError):
            history.prepare(corrupted, samples, stations)
    with pytest.raises(ValueError):
        history.prepare(f | dict(station_available="2018-01-01"), samples, stations)
