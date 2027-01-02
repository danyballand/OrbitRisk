"""Station dependence, prior-phase equivalence and information available on July 1."""

import json
from collections import defaultdict
from datetime import date
from statistics import mean
from zipfile import ZipFile

import pytest
from replay_assertions import assert_replay

from orbitrisk.catalog import coverage, harvest, spring
from orbitrisk.timeseries import coverage as replay
from orbitrisk.timeseries.fields import REGIONS


@pytest.fixture
def archive():
    with ZipFile(coverage.SNAPSHOT) as z:
        return json.loads(z.read("weather.json")), json.loads(z.read("sources.json"))


def test_original_spring_probabilities_and_equal_mix():
    original = {
        (s["code"], r["year"]): r for s in spring.report("wine")["sites"] for r in s["seasons"]
    }
    cases = 0
    for site in coverage.report()["sites"]:
        for r in site["seasons"]:
            old = original.get((site["code"], r["year"]))
            if not old or r["reason"]:
                assert r["trajectory"] is r["blend"] is None
                continue
            assert old["station"] == r["station"]
            assert old["actual"] == r["actual"] and old["as_of"] == r["as_of"]
            cases += 1
            old_weather = old["forecasts"]["weather"]["probabilities"]
            assert r["forecasts"]["pilot"]["probability"] == pytest.approx(
                old_weather["weather"], abs=1e-10
            )
            satellite = old["forecasts"]["satellite"]["probabilities"]
            if satellite:
                assert r["trajectory"] == satellite["trajectory"]
                assert r["blend"] == (r["trajectory"] + r["forecasts"]["full"]["probability"]) / 2
            else:
                assert r["trajectory"] is r["blend"] is None
    assert cases == 93
    for scope, prior in (("pilot", "weather"), ("satellite", "satellite")):
        current = coverage.report()["summary"][scope]
        previous = spring.report("wine")["summary"][prior]
        assert current["n"] == previous["n"] and current["positives"] == previous["positives"]


def test_station_years_share_weight():
    rows = coverage.predictions(coverage.report())
    stats = coverage.report()["summary"]["national"]
    for name, m in stats["methods"].items():
        errors = defaultdict(list)
        hits = set()
        unresolved = 0
        for r in rows:
            p = r[f"p_{name}"]
            if p is None:
                continue
            if r["actual"] is None:
                unresolved += int(p >= 0.5)
                continue
            key = r["station"], r["year"]
            errors[key].append((p - r["actual"]) ** 2)
            if p >= 0.5 and r["actual"]:
                hits.add(key)
        assert len(errors) == stats["station_years"]
        assert len(hits) == m["tp_station_years"]
        assert unresolved == m["unverified_alerts"]
        assert mean(mean(group) for group in errors.values()) == pytest.approx(m["station_brier"])


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("available", None),
        ("available", "2025-07-01"),
        ("modified", None),
        ("modified", "2025-07-01T10:59:00+00:00"),
    ],
)
def test_one_missing_or_late_rain_source_hides_predictors(archive, key, value):
    raw = archive[0]["07510-2025"]
    raw["months"][0]["sources"][-1][key] = value
    row = replay._weather(raw, "07510", 2025, date(2025, 7, 1))
    assert row["reason"]
    assert row["rain_mm"] is row["temp_c"] is row["frost_days"] is None


def test_changed_test_production_and_prior_region_yields_cannot_alter_forecasts(archive):
    pytest.importorskip("sklearn")
    weather, sources = archive
    data = coverage.report()
    inputs = [{k: v for k, v in s.items() if k != "seasons"} for s in data["sites"]]
    snapshot = harvest.load()[0].model_copy(deep=True)
    # Compare the clean and poisoned replays exactly on this runtime. Only
    # comparing against the archived fit involves another numerical backend.
    clean, _, _ = replay.replay(
        inputs, weather, snapshot, sources["harvest"], spring.report("wine")
    )
    assert_replay(clean["sites"], data["sites"])
    for r in snapshot.records:
        if r.crop == "wine" and (r.year >= 2024 or REGIONS[r.department] == "75"):
            object.__setattr__(r, "production", 0.0)
    # A missing future weather edition for another region can only affect the last test year.
    weather["07015-2025"]["station_available"] = "2025-07-01"
    altered, _, _ = replay.replay(
        inputs, weather, snapshot, sources["harvest"], spring.report("wine")
    )
    both = [
        (r, q)
        for a, b in zip(clean["sites"], altered["sites"], strict=True)
        if a["region"] == "75"
        for r, q in zip(a["seasons"], b["seasons"], strict=True)
    ]
    assert any(r["actual"] != q["actual"] for r, q in both)
    for r, q in both:
        assert r["forecasts"] == q["forecasts"]
        assert r["trajectory"] == q["trajectory"] and r["blend"] == q["blend"]
