"""Issue dates, boundary rainfall and consistency with the wider July wine network."""

import gzip
import json
from datetime import UTC, date, datetime, timedelta
from zipfile import ZipFile

import pytest

from orbitrisk.catalog import coverage, harvest
from orbitrisk.catalog import season_weather as synop
from orbitrisk.timeseries import wine_calendar as calendar
from orbitrisk.timeseries.fields import REGIONS

STATION = "07510"


def test_june_files_are_pinned_to_their_own_versions(tmp_path, monkeypatch):
    assert set(synop.JUNE) == set(range(2014, 2026))
    assert synop.JUNE[2014][0].startswith("2015-03-03")
    assert synop.JUNE[2015][0].startswith("2015-11-12")
    monkeypatch.setattr(synop.may, "ROOT", tmp_path)
    path = tmp_path / "synop.202506.csv.gz"
    path.write_bytes(b"modified")
    with pytest.raises(ValueError, match="Empreinte"):
        synop._read(2025, 6, fetch=True)
    assert path.read_bytes() == b"modified"


@pytest.fixture
def weather(monkeypatch):
    monkeypatch.setattr(synop.may, "STATIONS", {STATION: ("Bordeaux", -0.68, 44.83)})
    monkeypatch.setattr(synop.network, "YEARS", (2025,))

    def read(year, month):
        first = datetime(year, month, 1, tzinfo=UTC)
        boundary = datetime(year, month + 1, 1, tzinfo=UTC)
        rows = ["numer_sta;date;t;rr3"]
        stamp = first
        while stamp < boundary:
            # +26 °C all of May and June. Rainfall totals increase by 10 mm at boundaries.
            rain = 11 if stamp == first else 1
            temp = 299.15 if month >= 5 else 272.15
            rows.append(f"{STATION};{stamp:%Y%m%d%H%M%S};{temp};{rain}")
            stamp += timedelta(hours=3)
        end = boundary - timedelta(hours=3)
        return gzip.compress("\n".join(rows).encode()), dict(
            available=end.date().isoformat(),
            observed_through=end.isoformat(),
            modified=(end + timedelta(minutes=10)).isoformat(),
        )

    monkeypatch.setattr(synop, "_read", read)
    return synop.observations()


def test_each_forecast_ends_at_21_utc_and_counts_internal_boundaries_once(weather):
    for horizon, days in zip(calendar.HORIZONS, [31, 61, 92, 122], strict=True):
        row = calendar.project(weather, STATION, 2025, date(2025, horizon, 1))
        assert not row["reason"]
        assert row["rain_coverage_pct"] == 100
        assert row["features"] == dict(
            temp_c=-1 if horizon <= 6 else 26,
            rain_mm=days * 8 - 1 + (horizon - 5) * 10,
            frost_days=min(61, days),
            hot_days=max(0, days - 61),
            hot_spell=max(0, days - 61),
        )


def test_june_and_its_midnight_report_cannot_change_a_july_forecast(weather):
    july = date(2025, 7, 1)
    original = calendar.project(weather, STATION, 2025, july)
    months = weather["07510-2025"]["months"]
    months[-1].clear()
    months[-2]["through_midnight"].clear()
    assert original == calendar.project(weather, STATION, 2025, july)
    del months[-1]
    assert original == calendar.project(weather, STATION, 2025, july)
    with pytest.raises(ValueError, match="période"):
        calendar.project(weather, STATION, 2025, date(2025, 8, 1))


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("available", None),
        ("modified", None),
        ("available", "2025-06-01"),
        ("modified", "2025-06-01T00:00:00+00:00"),
    ],
)
def test_archives_must_be_available_strictly_before_the_forecast(weather, key, value):
    weather["07510-2025"]["months"][1]["source"][key] = value
    row = calendar.project(weather, STATION, 2025, date(2025, 6, 1))
    assert row["reason"] and row["features"] is row["rain_coverage_pct"] is None
    assert calendar.project(weather, STATION, 2025, date(2025, 5, 1))["features"]
    if value:
        assert calendar.project(weather, STATION, 2025, date(2026, 6, 1))["features"]


def test_bad_issue_or_rain_boundary_rejected_and_partial_measurements_not_imputed(weather):
    for cutoff in (date(2025, 4, 1), date(2024, 5, 1), date(2025, 6, 2)):
        with pytest.raises(ValueError, match="Échéance"):
            calendar.project(weather, STATION, 2025, cutoff)
    march = weather["07510-2025"]["months"][0]
    march["rain_mm"] = None
    assert calendar.project(weather, STATION, 2025, date(2025, 5, 1))["features"] is None
    assert calendar.project(weather, STATION, 2025, date(2025, 6, 1))["features"]
    march["through_midnight"]["rain_through"] = march["rain_through"]
    with pytest.raises(ValueError, match="précipitations"):
        calendar.project(weather, STATION, 2025, date(2025, 6, 1))


def test_july_reproduces_the_frozen_network_and_excludes_future_and_local_labels(monkeypatch):
    pytest.importorskip("sklearn")
    monkeypatch.setattr(calendar, "HORIZONS", (7,))
    with ZipFile(coverage.SNAPSHOT) as z:
        weather = json.loads(z.read("weather.json"))
        versions = json.loads(z.read("sources.json"))["harvest"]
    # For July the old archive already holds complete March and April months.
    # The first two 21 UTC estimates are never selected in this projection.
    for series in weather.values():
        for month in series["months"]:
            month["source"] = month["sources"][0]
            if month["month"] < 5:
                month["through_midnight"] = {k: v for k, v in month.items() if k.startswith("rain")}
                month["rain_mm"] = None

    sites = coverage.report()["sites"]
    previous = {(s["code"], r["year"]): r for s in sites for r in s["seasons"]}
    rows, folds = calendar.replay(sites, weather, harvest.load()[0], versions)
    assert len(rows) == len(previous) == 480
    for fold in folds:
        for sample in fold["train"]:
            assert sample["year"] <= int(fold["as_of"][:4]) - 2
            assert REGIONS[sample["department"]] != fold["region"]
            assert sample["available"] < fold["as_of"]
        assert all("y" not in sample for sample in fold["test"])
    for row in rows:
        old = previous[row["department"], row["year"]]
        assert row["reason"] == old["reason"] and row["actual"] == old["actual"]
        if row["reason"]:
            assert row["probabilities"] is None
            continue
        model = old["forecasts"]["full"]
        assert row["train_n"] == model["train_n"] and row["last_year"] == model["last_year"]
        assert row["probabilities"] == pytest.approx(
            {"frequency": model["frequency"], "weather": model["probability"]}, abs=1e-10
        )


def _fold(horizon):
    def sample(code, year):
        return dict(
            department=code,
            year=year,
            x={k: int(code) + year - 2020 + horizon for k in calendar.spring.WEATHER},
            available="2024-01-01",
        )

    # Give each issue one extra training case and a different set of test departments.
    train = [
        sample(c, y) | dict(y=i % 2)
        for y in (2021, 2022)
        for i, c in enumerate(("11", "34", "84", "51", "21"))
    ]
    extra = {5: "03", 6: "04", 7: "05", 8: "06"}[horizon]
    test = [sample("33", 2025)]
    if horizon == 5:
        test.append(sample("16", 2025))
    return dict(
        region="75",
        as_of=f"2025-0{horizon}-01",
        horizon=horizon,
        train=[*train, sample(extra, 2023) | dict(y=1)],
        test=test,
    )


def test_sensitivity_intersects_only_training_identifiers_and_never_mutates_base_folds():
    pytest.importorskip("sklearn")
    folds = [_fold(h) for h in calendar.HORIZONS]
    missing = _fold(5) | dict(region="44")
    fixed = calendar.fixed_training([missing, *folds])
    assert len(fixed) == len(folds)
    for old, new in zip(folds, fixed, strict=True):
        assert old["train"][:-1] == new["train"]
        assert new["train_n"] == 10 and new["frequency"] == 0.4
        assert new["train_years"] == [2021, 2022]
        for before, after in zip(old["test"], new["test"], strict=True):
            assert "probabilities" not in before
            assert after == before | dict(probabilities=after["probabilities"])
            assert after["probabilities"]["frequency"] == 0.4
            assert 0 < after["probabilities"]["weather"] < 1

    # A too-small intersection must abstain even if the original folds were large enough.
    folds[0]["train"].pop(0)
    insufficient = calendar.fixed_training(folds)
    assert len(insufficient) == 4
    for fold in insufficient:
        assert fold["reason"] and fold["train_n"] == 9
        assert all(t["probabilities"] is None for t in fold["test"])


def test_sensitivity_rejects_duplicate_issues_or_training_cases():
    fold = _fold(7)
    with pytest.raises(ValueError, match="Échéance"):
        calendar.fixed_training([fold, fold])
    fold["train"].append(fold["train"][0])
    with pytest.raises(ValueError, match="Exemple"):
        calendar.fixed_training([fold])
