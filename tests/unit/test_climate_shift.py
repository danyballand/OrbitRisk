"""Independent audit of climate scores, southern seasons and point exports."""

import calendar
import csv
import hashlib
import io
import json
from statistics import mean
from urllib.parse import parse_qs, urlsplit
from zipfile import ZipFile

import pytest

from orbitrisk.catalog import climate_shift as archive
from orbitrisk.catalog import climate_shift_build, world_weather
from orbitrisk.timeseries import climate_shift as shift


def _synthetic():
    return [
        dict(year=y, month=m, hot=m, temp=0.0, rain=5.0, soil=0.25)
        for y in range(1981, 2026)
        for m in range(1, 13)
    ]


def test_southern_calendar_leap_day_and_civil_rain():
    months = _synthetic()
    for r in months:
        if r["year"] == 2019 and r["month"] == 10:
            r.update(temp=10, rain=300)
        if r["year"] == 2020 and r["month"] == 2:
            r.update(temp=20, soil=0.75)
        if r["year"] == 2020 and r["month"] == 12:
            r.update(temp=40, rain=12)
    shift.validate(months)
    long = shift.season(months, 2020, True, shift.PROFILES["pinot"])
    short = shift.season(months, 2020, True, shift.PROFILES["carrot"])
    north = shift.season(months, 2020, False, shift.PROFILES["wine"])
    assert long["rain"] == short["rain"] == north["rain"] == 67
    assert long["temp"] == pytest.approx((10 * 31 + 20 * 29) / 213)
    assert long["soil"] == pytest.approx(25 + 50 * 29 / 213)
    assert short["temp"] == pytest.approx(10 * 31 / 123)
    assert long["hot"] == 43 and short["hot"] == 34
    assert north["hot"] == sum(range(4, 11)) and north["temp"] == 0
    with pytest.raises(ValueError):
        shift.season(months, 1981, True, shift.PROFILES["wine"])


@pytest.mark.parametrize(
    "bad",
    [
        {"month": 2},
        {"soil": 1.01},
        {"temp": float("nan")},
        {"rain": -1},
        {"hot": 32},
    ],
)
def test_bad_input_never_becomes_a_zero(bad):
    months = _synthetic()
    months[0].update(bad)
    with pytest.raises(ValueError):
        shift.validate(months)
    with pytest.raises(ValueError):
        shift.validate(months[1:])


def test_target_penalty_bounds_and_annual_mean_of_scores():
    pinot = shift.PROFILES["pinot"]
    assert shift.score(14, 700, pinot, 70) == shift.score(16, 850, pinot, 70) == 100
    assert shift.score(10, 1250, pinot, 70) == 0
    assert shift.score(12, 700, pinot, 70) == 65
    assert shift.score(12, 700, pinot, 90) == 55
    assert shift.score(14, 1050, pinot, 70) == 85
    months = _synthetic()
    for m in months:
        m.update(temp=10 if m["year"] % 2 else 20, rain=65)
    point = dict(id="x", name="A", country="B", lat=1, lon=0, monthly=months)
    panel = shift.evaluate(point)["profiles"]["pinot"]
    assert panel["baseline"]["temp"] == 15
    assert panel["baseline"]["score"] == 30  # scoring the 10-year means would give 100
    with pytest.raises(ValueError):
        shift.average(panel["annual"][:9])
    with pytest.raises(ValueError):
        shift.average(panel["annual"][:9] + [panel["annual"][10]])


def test_reissue_offline_and_match_all_months(monkeypatch):
    def no_network(*args):
        pytest.fail("A check of the archive should not access the provider")

    monkeypatch.setattr(world_weather, "weather", no_network)
    climate_shift_build.verify()
    data = archive.report()
    assert data["years"] == list(range(1982, 2026))
    assert data["baseline"] == [1982, 1991] and data["recent"] == [2016, 2025]
    assert len(data["sites"]) == 28 and len({s["country"] for s in data["sites"]}) == 21
    assert data["profiles"] == shift.PROFILES
    with ZipFile(archive.SNAPSHOT) as z:
        assert data["version"] == hashlib.sha256(z.read("report.json")).hexdigest()
        sources = json.loads(z.read("sources.json"))
        for source in sources:
            params = parse_qs(urlsplit(source["url"]).query)
            assert params["start"] == ["19810101"] and params["end"] == ["20251231"]
            assert float(params["latitude"][0]) == source["lat"]
            assert float(params["longitude"][0]) == source["lon"]
            assert len(bytes.fromhex(source["sha256"])) == 32
        monthly = {(r["id"], r["year"], r["month"]): r for r in json.loads(z.read("monthly.json"))}
    assert len(monthly) == 28 * 45 * 12
    for site in data["sites"]:
        for name, result in site["profiles"].items():
            long = name in ("pinot", "wine")
            for row in result["annual"]:
                y, code = row["year"], site["id"]
                if site["lat"] < 0:
                    season = [(y - 1, m) for m in range(10, 13)] + [
                        (y, m) for m in range(1, 5 if long else 2)
                    ]
                else:
                    season = [(y, m) for m in range(4, 11 if long else 8)]
                days = {(a, b): calendar.monthrange(a, b)[1] for a, b in season}
                count = sum(days.values())
                assert row["hot"] == sum(monthly[code, a, b]["hot"] for a, b in season)
                for k, unit in (("temp", 1), ("soil", 100)):
                    total = sum(monthly[code, a, b][k] * days[a, b] for a, b in season)
                    assert row[k] == pytest.approx(unit * total / count)
                assert row["rain"] == pytest.approx(
                    sum(monthly[code, y, m]["rain"] for m in range(1, 13))
                )
                assert row["score"] == pytest.approx((row["score50"] + row["score90"]) / 2)
                assert 0 <= row["score"] <= 100
            for key in shift.METRICS:
                initial = mean(r[key] for r in result["annual"][:10])
                recent = mean(r[key] for r in result["annual"][-10:])
                assert result["baseline"][key] == pytest.approx(initial)
                assert result["recent"][key] == pytest.approx(recent)
                assert result["change"][key] == pytest.approx(recent - initial)


def test_export_all_windows_and_signed_differences():
    with ZipFile(io.BytesIO(archive.bundle())) as z:
        data = json.loads(z.read("manifest.json"))
        assert data == archive.report()
        checks = json.loads(z.read("sha256.json"))
        assert set(checks) == set(z.namelist()) - {"sha256.json"}
        for k, h in checks.items():
            assert hashlib.sha256(z.read(k)).hexdigest() == h
        assert data["files"].items() <= checks.items()
        features = json.loads(z.read("changes.geojson"))["features"]
        assert len({f["id"] for f in features}) == 28 * 4
        assert len(z.read("annual.csv").splitlines()) == 28 * 4 * 44 + 1
        windows = list(csv.DictReader(io.StringIO(z.read("windows.csv").decode())))
    assert len(windows) == 28 * 4 * 35
    lookup = {s["id"]: s for s in data["sites"]}
    for w in windows:
        start, end = int(w["start"]), int(w["end"])
        assert end - start == 9
        annual = lookup[w["id"]]["profiles"][w["profile"]]["annual"]
        assert float(w["score"]) == pytest.approx(
            mean(r["score"] for r in annual if start <= r["year"] <= end)
        )
    for f in features:
        props = f["properties"]
        site = lookup[props["id"]]
        assert f["geometry"] == dict(type="Point", coordinates=[site["lon"], site["lat"]])
        assert props["change_score"] == site["profiles"][props["profile"]]["change"]["score"]
