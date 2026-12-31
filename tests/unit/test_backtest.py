"""Expanding-window forecasts, with only the numerical estimators replaced."""

import calendar
from statistics import mean, median

import pytest

from orbitrisk.timeseries import backtest, forecast, forecast_models
from orbitrisk.timeseries.backtest_metrics import summarize

CODES = ("11", "34", "17", "33")


def panel(options):
    """Two departments per region, with a known publication date for every harvest."""
    data = {}
    for month in backtest.MONTHS:
        rows = []
        for year in range(2010, 2026):
            last = calendar.monthrange(year, month - 2)[1]
            for i, code in enumerate(CODES):
                eligible = options.target == "yield_ha" or year >= 2015
                y = (year + i) % 2 if options.target == "drop_10" else year - 2000 + i * 20
                rows.append(
                    dict(
                        id=f"{code}-{year}",
                        year=year,
                        department=code,
                        as_of=f"{year}-{month:02}-01",
                        observed_through=f"{year}-{month - 2:02}-{last}",
                        notice=f"{year + 1}-03-01",
                        eligible=eligible,
                        reasons=[] if eligible else ["reference"],
                        small_area=False,
                        x={"temp_c": year - 2010 + i + month},
                        y=y if eligible else None,
                    )
                )
        data[month] = dict(
            options=options.snapshot(month, options.test_from).model_dump(),
            features=[{"key": "temp_c"}],
            rows=rows,
            environment_sha256="weather",
            harvest_sha256="harvest",
            crop_label="Blé",
            yield_unit="t/ha",
            target_unit="",
            policy={},
            limitations="",
            reason_labels={},
        )
    return data


def row(data, month, key):
    return next(r for r in data[month]["rows"] if r["id"] == key)


def fold(report, year, month):
    return next(r for r in report["folds"] if (r["year"], r["month"]) == (year, month))


@pytest.fixture
def models(monkeypatch):
    """Keep the real training filters, reference, ranges, fingerprints and prediction path."""
    fitted = {}

    def fit(target, features, rows):
        return dict(
            features=features,
            sklearn_version="test",
            target=target,
            ids=[r["id"] for r in rows],
            average=mean(r["y"] for r in rows),
        )

    def predict(model, x):
        config = model["options"]
        fitted[config["test_from"], config["as_of"]] = model
        if model["target"] == "drop_10":
            return dict(linear=0.25, forest=0.75)
        return dict(linear=model["average"] + x["temp_c"], forest=model["average"])

    monkeypatch.setattr(forecast_models, "fit", fit)
    monkeypatch.setattr(forecast_models, "predict", predict)
    return fitted


def test_future_harvest_and_summer_inputs_do_not_change_april(models):
    options = backtest.Options(target="yield_ha", lag=2)
    data = panel(options)
    calls = []
    before = backtest.evaluate(options, data, lambda y, m: calls.append((y, m)))
    assert len(calls) == len(set(calls)) == 35
    for year, month in calls:
        audit = fold(before, year, month)
        assert audit["last_year"] == year - 2
        assert audit["embargoed"] == len(CODES)
        assert audit["train_n"] == (year - 2011) * len(CODES)
        assert all(int(key[-4:]) <= year - 2 for key in models[year, month]["ids"])
    for month, snapshot in data.items():
        snapshot["rows"].reverse()
        for r in snapshot["rows"]:
            if r["year"] >= 2022:
                r["y"] += 500
                if month >= 7:
                    r["x"]["temp_c"] += 10
    after = backtest.evaluate(options, data)
    for a, b in zip(before["folds"], after["folds"], strict=True):
        assert (a["model_sha256"] == b["model_sha256"]) == (a["year"] < 2024)
    for a, b in zip(before["horizons"], after["horizons"], strict=True):
        old = next(r for r in a["rows"] if r["id"] == "33-2022")
        new = next(r for r in b["rows"] if r["id"] == "33-2022")
        assert new["actual"] == old["actual"] + 500
        assert (new["predictions"] == old["predictions"]) == (a["month"] < 7)
    assert after["primary_metric"] == "mae"


def test_held_out_region_never_contributes_to_model_or_reference(models):
    options = backtest.Options(holdout="75", target="yield_ha", test_from=2024, lag=1)
    data = panel(options)
    report = backtest.evaluate(options, data)
    assert set(report["held_out"]) == set(backtest.REGIONS["75"])
    for horizon in report["horizons"]:
        assert {r["department"] for r in horizon["rows"]} == {"17", "33"}
        for r in horizon["rows"]:
            model = models[r["year"], horizon["month"]]
            assert {key[:2] for key in model["ids"]} == {"11", "34"}
            assert set(model["baseline"]["departments"]) == {"11", "34"}
            history = [
                s["y"]
                for s in data[4]["rows"]
                if s["department"] in ("11", "34") and s["year"] < r["year"]
            ]
            assert r["predictions"]["baseline"] == median(history)
    for snapshot in data.values():
        for r in snapshot["rows"]:
            if r["department"] in ("17", "33") and r["year"] < 2024:
                r.update(y=9999, x={"temp_c": 90})
    assert backtest.evaluate(options, data)["folds"] == report["folds"]


@pytest.mark.parametrize("target", ["drop_10", "change_pct"])
def test_late_and_undated_notices_also_affect_five_subsequent_labels(models, target):
    options = backtest.Options(target=target, test_from=2025, lag=1, dated_only=True)
    data = panel(options)
    for month in data:
        row(data, month, "33-2017")["notice"] = "2025-05-01"
        row(data, month, "11-2014")["notice"] = None
    report = backtest.evaluate(options, data)
    april, may = fold(report, 2025, 4), fold(report, 2025, 5)
    assert april["late"] == 6 and may["late"] == 0
    assert april["unknown_blocked"] == may["unknown_blocked"] == 5
    assert set(models[2025, 5]["ids"]) - set(models[2025, 4]["ids"]) == {
        f"33-{year}" for year in range(2017, 2023)
    }
    relaxed = backtest.evaluate(options.model_copy(update={"dated_only": False}), data)
    assert fold(relaxed, 2025, 4)["unknown_included"] == 5
    assert fold(relaxed, 2025, 4)["train_n"] == april["train_n"] + 5


def test_only_intersection_of_successful_forecasts_is_scored(models):
    options = backtest.Options(target="drop_10", test_from=2023, lag=1)
    data = panel(options)
    for snapshot in data.values():
        for r in snapshot["rows"]:
            if r["year"] < 2022 and r["eligible"]:
                r["y"] = 0
            if r["year"] == 2022:
                r["notice"] = "2023-05-01"  # April 2023 training has just one class.
    row(data, 8, "33-2024").update(eligible=False, reasons=["weather"])
    report = backtest.evaluate(options, data)
    assert report["primary_metric"] == "brier"
    assert report["counts"] == dict(published=12, paired=7, excluded=5)
    assert report["years"] == [2024, 2025]
    assert fold(report, 2023, 4)["error"] and fold(report, 2023, 5)["paired_n"] == 0
    assert fold(report, 2024, 4)["test_n"] == 4 and fold(report, 2024, 4)["paired_n"] == 3
    assert fold(report, 2025, 4)["unpaired"] >= 1
    assert "33-2024" not in models[2025, 4]["ids"]
    reasons = {r["id"]: r["reasons"] for r in report["excluded"]}
    assert reasons["11-2023"] == {"4": ["fit"]}
    assert reasons["33-2024"] == {"8": ["weather"]}
    assert [h["available"] for h in report["horizons"]] == [8, 12, 12, 12, 11]
    ids = [[r["id"] for r in h["rows"]] for h in report["horizons"]]
    assert all(keys == ids[0] for keys in ids)
    for h in report["horizons"]:
        observed = [r["actual"] for r in h["rows"]]
        assert h["scores"]["linear"]["brier"] == pytest.approx(
            mean((y - 0.25) ** 2 for y in observed)
        )


def test_omitting_each_campaign_reweights_by_remaining_observation_count():
    rows = []
    for year, n, baseline, linear, forest in (
        (2019, 3, 4, 3, 2),
        (2020, 1, 3, 2, 0),
        (2021, 1, 1, 2, 2),
    ):
        for i in range(n):
            rows.append(
                dict(
                    year=year,
                    department=CODES[i],
                    actual=0,
                    predictions=dict(baseline=baseline, linear=linear, forest=forest),
                )
            )
    summary = summarize("yield_ha", rows)
    backtest._stability(summary, "mae")
    linear, forest = (summary["comparisons"][k] for k in ("linear", "forest"))
    assert linear["years_better"] == 2 and linear["improvement_pct"] > 0
    assert linear["gain_without_year"]["2019"] == 0 and not linear["repeated"]
    assert forest["gain_without_year"] == {"2019": 1, "2020": 1.25, "2021": 2.25}
    assert forest["repeated"]
    single = summarize("yield_ha", rows[:3])
    backtest._stability(single, "mae")
    assert not single["comparisons"]["linear"]["repeated"]
    assert single["comparisons"]["linear"]["gain_without_year"] == {}


def test_refuse_inconsistent_dates_versions_and_unusable_cohorts(models):
    options = backtest.Options(test_from=2025, dated_only=True)
    for bad in (dict(holdout="00"), dict(lag=0), dict(lag=3), dict(test_from=2018)):
        with pytest.raises(ValueError):
            backtest.Options(**bad)
    for change in (
        dict(y=0.25),
        dict(as_of="2025-04-02"),
        dict(observed_through="2025-03-01"),
        dict(observed_through="2025-02-31"),
        dict(observed_through="2025-02-27"),
    ):
        data = panel(options)
        row(data, 4, "33-2025").update(change)
        with pytest.raises(ValueError):
            backtest.evaluate(options, data)
    data = panel(options)
    data[8]["rows"].append(data[8]["rows"][0])
    with pytest.raises(ValueError, match="Doublon"):
        backtest.evaluate(options, data)
    data = panel(options)
    for snapshot in data.values():
        snapshot["rows"].append(dict(snapshot["rows"][0], id="another-id"))
    with pytest.raises(ValueError, match="Doublon"):
        backtest.evaluate(options, data)
    data = panel(options)
    data[7]["harvest_sha256"] = "other"
    with pytest.raises(ValueError):
        backtest.evaluate(options, data)
    data = panel(options)
    for snapshot in data.values():
        for r in snapshot["rows"]:
            r["notice"] = None
    with pytest.raises(forecast.InsufficientData, match="notice"):
        backtest.evaluate(options, data)
    with pytest.raises(forecast.InsufficientData, match="comparable"):
        backtest.evaluate(options.model_copy(update={"holdout": "94"}), data)


def test_real_gironde_one_campaign_five_forecasts():
    pytest.importorskip("sklearn")
    options = backtest.Options(
        crop="wine",
        target="yield_ha",
        features="weather",
        holdout="75",
        test_from=2025,
        dated_only=True,
    )
    data = backtest.datasets(options)
    result = backtest.evaluate(options, data)
    assert len(result["folds"]) == len(result["horizons"]) == 5
    for horizon in result["horizons"]:
        gironde = next(r for r in horizon["rows"] if r["department"] == "33")
        assert gironde["actual"] == pytest.approx(3189493.35 / 91264.3957)
        assert gironde["as_of"] == f"2025-{horizon['month']:02}-01"
        assert gironde["observed_through"].startswith(f"2025-{horizon['month'] - 2:02}-")
        assert set(gironde["predictions"]) == {"baseline", "linear", "forest"}


def test_matched_weather_keeps_full_coverage_exclusions_and_only_weather_predictors():
    full = backtest.datasets(backtest.Options())
    selected = backtest.Options(features="weather", match_features=True)
    matched = backtest.datasets(selected)
    assert any("ndvi" in r["reasons"] for t in full.values() for r in t["rows"])
    for m in backtest.MONTHS:
        fields = {f["key"] for f in matched[m]["features"]}
        assert len(fields) == 6 and "ndvi" not in fields
        for row, ref in zip(matched[m]["rows"], full[m]["rows"], strict=True):
            assert row["eligible"] == ref["eligible"]
            assert row["reasons"] == ref["reasons"]
            assert row["x"] == {k: ref["x"][k] for k in fields}
