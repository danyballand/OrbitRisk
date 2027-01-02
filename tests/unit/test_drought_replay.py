"""Reproduce the 30 decisions and paired 2023 control from the frozen scene summaries."""

import csv
import json
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path
from runpy import run_path
from statistics import quantiles

import pytest
from pyproj import Geod
from shapely.geometry import shape

from orbitrisk.processing.datacube import TimedObservationStats
from orbitrisk.processing.observation import ObservationStats
from orbitrisk.timeseries.baseline import seasonal_baseline
from orbitrisk.timeseries.compositing import composite_observations
from orbitrisk.timeseries.window import Sample, window_signal

ROOT = Path(__file__).parents[2]
DATA = ROOT / "docs" / "drought"
CASES = [(year, False) for year in (2021, 2022, 2023)] + [(2023, True)]


def read(name):
    with (DATA / f"{name}.csv").open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def key(row):
    return row["parcel"], int(row["summer"]), row["reference"]


def test_closest_eligible_station_and_complete_daily_rainfall():
    weather = json.loads((DATA / "weather.json").read_bytes())
    stations = read("stations")
    geometry = ROOT / "data/aoi/rpg_2023_vineyard_candidates"
    geod = Geod(ellps="WGS84")
    for parcel, match in weather["matches"].items():
        doc = json.loads((geometry / f"{parcel.lower()}.geojson").read_bytes())
        c = shape(doc["geometry"]).centroid
        distance, station = min(
            (geod.inv(c.x, c.y, float(r["longitude"]), float(r["latitude"]))[2], r["station"])
            for r in stations
            if int(r["normal_summers"]) >= 25
        )
        expected = (
            {"station": station, "km": round(distance / 1000, 3)} if distance <= 30000 else None
        )
        assert match == expected
    expected = {
        (code, y): mm for code, s in weather["stations"].items() for y, mm in s["mm"].items()
    }
    for row in read("daily_rain"):
        key = row.pop("station"), row.pop("year")
        values = list(map(float, row.values()))
        assert len(values) == 62 and min(values) >= 0
        assert round(sum(values), 1) == expected.pop(key)
    assert not expected


def test_census_and_rain_labels():
    manifest = json.loads(
        (ROOT / "examples/rpg_2023_vineyard_candidate_manifest.json").read_bytes()
    )
    parcels = {r["aoi_id"] for r in manifest["aois"]}
    cases = read("cases")
    alt = read("sensitivity")
    assert len(parcels) == 10 and len(cases) == 30 and len(alt) == 10
    assert {key(r) for r in cases + alt} == {
        (p, y, "2019|2020|2021" if alternate else f"{y - 3}|{y - 2}|{y - 1}")
        for p in parcels
        for y, alternate in CASES
    }
    weather = json.loads((DATA / "weather.json").read_bytes())
    for r in cases + alt:
        match = weather["matches"][r["parcel"]]
        if match is None:
            assert r["dry"] == r["rain_mm"] == r["station"] == ""
            continue
        assert match["station"] == r["station"] and float(r["km"]) == match["km"] <= 30
        mm = weather["stations"][r["station"]]["mm"]
        normal = [v for y, v in mm.items() if 1991 <= int(y) <= 2020]
        assert len(normal) == int(r["normals"]) >= 25
        threshold = round(quantiles(normal, n=5, method="inclusive")[0], 2)
        assert float(r["p20_mm"]) == threshold
        assert float(r["rain_mm"]) == mm[r["summer"]]
        assert r["dry"] == str(mm[r["summer"]] <= threshold)
    controls = [r for r in cases if r["dry"] == "False" and r["trigger"]]
    assert len(controls) == 13
    assert sum(r["trigger"] == "True" for r in controls) == 10
    assert sum(r["low"] == "True" for r in controls) == 4


def test_replay_selected_images_ema_and_percentiles():
    inputs = defaultdict(list)
    for r in read("observations"):
        obs = date.fromisoformat(r["observed"])
        stats = ObservationStats(
            int(r["valid_pixels"]),
            float(r["cloud_pct"]),
            r["quality"],
            r["flags"].split("|") if r["flags"] else [],
            {"ndmi": {"mean": float(r["ndmi"])}} if r["ndmi"] else {},
            {},
        )
        inputs[r["parcel"], obs.year].append(TimedObservationStats(obs, stats))
    assert len(inputs) == len(read("scenes")) == 60
    for s in read("scenes"):
        records = inputs[s["parcel"], int(s["year"])]
        assert s["status"] == "ok" and not s["attempt_errors"]
        assert [o.observed_at.strftime("%Y%m%d") for o in records] == [
            item.split("_")[2][:8] for item in s["items"].split("|")
        ]
    periods = defaultdict(list)
    for r in read("periods"):
        periods[key(r)].append(r)
    assert len(periods) == 40
    for case in read("cases") + read("sensitivity"):
        parcel, year, reference = key(case)
        start, end = date(year, 7, 1), date(year, 8, 31)
        years = list(map(int, reference.split("|")))
        anchor = date(year - 3, 6, 1)
        if year == 2023 and 2022 not in years:
            anchor -= timedelta(days=370)
        history, target = [], []
        for y in [*years, year]:
            selected = composite_observations(
                [o for o in inputs[parcel, y] if y < year or start <= o.observed_at <= end],
                temporal="P10D",
                start=anchor,
                end=end,
            )
            for composite in selected:
                o = composite.selected
                ndmi = o.stats.index_stats.get("ndmi", {}).get("mean")
                reject = o.stats.quality == "rejected" or ndmi is None
                if y == year:
                    target.append(Sample(o.observed_at, ndmi, reject))
                elif not reject:
                    history.append((o.observed_at, ndmi))
        assert {d.year for d, _ in history} == set(years)
        window = window_signal(
            target,
            start=start,
            end=end,
            anchor=anchor,
            temporal="P10D",
            alpha=0.35,
            threshold=0.15,
            min_consecutive=2,
        )
        rows = periods[key(case)]
        assert len(rows) == int(case["expected"]) == 7
        assert [r["observed"] for r in rows if r["observed"]] == [
            o.observed.isoformat() for o in target
        ]
        assert [float(r["ndmi"]) if r["ndmi"] else None for r in rows if r["observed"]] == [
            t.value for t in target
        ]
        for quality in ("missing", "poor", "moderate"):
            assert sum(r["quality"] == quality for r in rows) == int(case[quality])
        assert window.rejected_count == int(case["unusable"])
        usable = [v is not None for v in window.smoothed]
        assert sum(usable) == int(case["usable"])
        pair = any(a and b for a, b in zip(usable, usable[1:], strict=False))
        assert case["trigger"] == (str(bool(window.critical_periods)) if pair else "")
        assert case["episodes"] == "|".join(f"{e.start}/{e.end}" for e in window.critical_periods)
        ranks = []
        for row, ema in zip(rows, window.smoothed, strict=True):
            if ema is None:
                assert row["ema"] == row["percentile"] == ""
                continue
            assert float(row["ema"]) == pytest.approx(ema, abs=1e-12)
            day = date.fromisoformat(row["observed"])
            dates, values = zip(*history, strict=True)
            rank = seasonal_baseline(
                [*dates, day], [*values, float(row["ndmi"])], max_years=year - years[0]
            ).get(len(history))
            if rank is None:
                assert row["percentile"] == ""
                continue
            assert rank.baseline_count == int(row["baseline_n"])
            assert rank.percentile == float(row["percentile"])
            if any(e.start <= day <= e.end for e in window.critical_periods):
                ranks.append(rank.percentile)
        assert case["episode_min"] == (str(min(ranks)) if ranks else "")
        assert case["low"] == (str(min(ranks) <= 0.25) if ranks else "")


def test_reference_change_keeps_2023_images_and_decisions_fixed():
    cases = [r for r in read("cases") if r["summer"] == "2023"]
    changed = set()
    for a, b in zip(cases, read("sensitivity"), strict=True):
        assert {k for k in a if a[k] != b[k]} <= {"reference", "episode_min", "low"}
        if a["low"] != b["low"]:
            changed.add(a["parcel"])
            assert a["low"] == "False" and b["low"] == "True"
    assert changed == {"FR_RPG23_BORDEAUX_RIGHT_BANK_02", "FR_RPG23_SAUTERNES_01"}
    rows = [r for r in read("periods") if r["summer"] == "2023"]
    for i in range(0, len(rows), 14):
        for a, b in zip(rows[i : i + 7], rows[i + 7 : i + 14], strict=True):
            assert {k for k in a if a[k] != b[k]} <= {"reference", "baseline_n", "percentile"}


def test_missing_collection_is_reported_without_a_negative_verdict(tmp_path, monkeypatch):
    replay = run_path(str(ROOT / "scripts/replay_drought.py"))
    monkeypatch.chdir(ROOT)
    output = tmp_path / "result"
    replay["run"](tmp_path, json.loads((DATA / "weather.json").read_bytes()), output)
    with (output / "cases.csv").open() as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 30
    assert all(
        r["status"] == "collection_failed" and not r["trigger"] and not r["low"] for r in rows
    )
