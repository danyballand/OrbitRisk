"""Paired forecasts on synthetic harvest records and monthly satellite indices."""

import json
from datetime import date, timedelta

import pytest

from orbitrisk.timeseries import forecast_models, season_backtest, training


@pytest.fixture
def panel(monkeypatch):
    sites, rows, calls = [], {}, []
    for i, code in enumerate(("01", "02", "03", "04", "05", "06")):
        seasons = []
        sites.append(dict(code=code, seasons=seasons))
        for year in range(2013, 2026):
            for m in (6, 7, 8):
                rows[code, year, m] = dict(
                    id=f"{code}-{year}",
                    department=code,
                    year=year,
                    notice=f"{year + 1}-05-15",
                    as_of=f"{year}-{m:02d}-01",
                    observed_through=(date(year, m - 1, 1) - timedelta(days=1)).isoformat(),
                    x={"temp_c": 0.2, "ignored": 999},
                    y=(i + year) % 2,
                    eligible=True,
                    reasons=[],
                )
            if year >= 2018:
                months = [dict(month=m, ndvi=0.4, ndmi=0.6) for m in range(3, 9)]
                seasons.append(dict(year=year, months=months))

    def build(options):
        assert options.features == "weather" and options.target == "drop_10"
        return dict(
            rows=[r for (_, _, m), r in rows.items() if m == options.as_of],
            features=[dict(key="temp_c")],
            environment_sha256="environment",
            harvest_sha256="harvest",
        )

    def fit(target, features, train):
        calls.append(train)
        assert all(list(r["x"]) == features for r in train)
        return dict(target=target, features=features, sklearn_version="test")

    def predict(model, x):
        key = model["features"][-1].removesuffix("_missing")
        return dict(linear=x.get(key, x["temp_c"]), forest=0.999)

    monkeypatch.setattr(training, "build", build)
    monkeypatch.setattr(forecast_models, "fit", fit)
    monkeypatch.setattr(forecast_models, "predict", predict)
    return sites, rows, calls


def test_identical_training_and_test_cases_for_all_dates_and_methods(panel):
    sites, _, calls = panel
    report = season_backtest.evaluate("wheat", sites)
    assert report["years"] == [2021, 2022, 2023, 2024, 2025]
    assert report["n"] == 30 and report["positives"] == 15
    assert len(calls) == 75
    assert [h["month"] for h in report["horizons"]] == [6, 7, 8]
    for j, horizon in enumerate(report["horizons"]):
        scores = horizon["scores"]
        assert scores["weather"]["brier"] == pytest.approx(0.34)
        assert scores["last"]["fn"] == 15
        assert scores["trajectory"]["tp"] == scores["trajectory"]["fp"] == 15
        assert horizon["gain"] == pytest.approx(dict(last=0.08, growth=0.08, trajectory=0.08))
        assert horizon["annual"]["2021"]["baseline"]["brier"] == pytest.approx(0.25)
        assert horizon["rows"][0]["observed_months"] == list(range(3, j + 5))
        for i, fold in enumerate(horizon["folds"]):
            assert fold["cutoff"] == f"{fold['year']}-06-01"
            assert fold["as_of"] == f"{fold['year']}-{j + 6:02d}-01"
            assert fold["train_n"] == (i + 2) * 6
            assert fold["paired_n"] == fold["test_n"] == 6
            assert fold["unpaired"] == 0
            assert fold["history_only"] == 30
            assert fold["train_ids"] == report["horizons"][0]["folds"][i]["train_ids"]
            p = 25 * j + 5 * i
            for sample in calls[p : p + 5]:
                assert [r["id"] for r in sample] == fold["train_ids"]
                assert all(2018 <= r["year"] <= fold["year"] - 2 for r in sample)
            assert calls[p][0]["x"] == {"temp_c": 0.2}
            assert calls[p + 1][0]["x"] == {
                "temp_c": 0.2,
                f"ndvi_{4 + j}": 0.4,
                f"ndvi_{4 + j}_missing": 0,
            }
            growth = calls[p + 2][0]["x"]
            trajectory = calls[p + 3][0]["x"]
            assert calls[p + 4][0]["x"] == {
                k: v for k, v in trajectory.items() if k == "temp_c" or k.endswith("_missing")
            }
            assert growth == {
                "temp_c": 0.2,
                **{f"ndvi_{m}": 0.4 for m in range(3, j + 5)},
                **{f"ndvi_{m}_missing": 0 for m in range(3, j + 5)},
            }
            assert trajectory == {**growth, **{f"ndmi_{m}": 0.6 for m in range(3, j + 5)}}
    json.dumps(report, allow_nan=False)
    assert report == season_backtest.evaluate("wheat", sites[::-1])


def test_gaps_use_only_training_medians_and_report_missing_values(panel):
    sites, _, calls = panel
    for site in sites:
        for season in site["seasons"]:
            if season["year"] <= 2019:
                season["months"][0]["ndmi"] = None
            else:
                season["months"][1]["ndvi"] = 0.95
    sites[0]["seasons"][0]["months"][1]["ndvi"] = None
    sites[0]["seasons"][3]["months"].pop(1)
    june = season_backtest.evaluate("wine", sites)["horizons"][0]
    assert june["n"] == 30
    assert june["folds"][0]["medians"] == {"ndvi_3": 0.4, "ndvi_4": 0.4, "ndmi_4": 0.6}
    assert "ndmi_3" not in calls[3][0]["x"]
    assert calls[3][0]["x"]["ndmi_4_missing"] == 0
    assert calls[2][0]["x"]["ndvi_4_missing"] == 1
    assert calls[2][1]["x"]["ndvi_4_missing"] == 0
    case = june["rows"][0]
    assert case["last"] == 0.4 and case["trajectory"] == 0.6
    assert case["missing_months"] == [4] and case["observed_months"] == [3]
    assert case["missing_features"] == ["ndvi_4", "ndmi_4"]


def test_notices_and_post_prediction_pairing(panel):
    sites, rows, calls = panel
    for m in (6, 7, 8):
        rows["01", 2013, m]["notice"] = "2021-06-02"  # Part of the 2018 reference.
        rows["02", 2014, m]["notice"] = None
    rows["03", 2021, 8].update(eligible=False, reasons=["weather"])
    sites[3]["seasons"][3]["months"] = sites[3]["seasons"][3]["months"][2:]
    report = season_backtest.evaluate("wine", sites)
    assert report["n"] == 28
    assert report["excluded"] == [
        dict(year=2021, department="03", months=[8], reasons=["weather"]),
        dict(year=2021, department="04", months=[6, 7, 8], reasons=["early_ndvi"]),
    ]
    for horizon in report["horizons"]:
        first, second = horizon["folds"][:2]
        assert first["test_n"] == (4 if horizon["month"] == 8 else 5)
        assert first["paired_n"] == 4 and first["train_n"] == 11
        assert first["late"] == 1 and first["unknown_included"] == 2
        assert "01-2018" not in first["train_ids"] and "01-2018" in second["train_ids"]
        assert [r["department"] for r in horizon["rows"][:4]] == ["01", "02", "05", "06"]
    assert all(len(sample) == 11 for sample in calls[:5])


def test_comparisons_weight_cases_when_omitting_each_year_without_refits(panel):
    sites, _, calls = panel
    # Keep 6, 5 and 4 cases in 2021–23 respectively.
    for i, site in enumerate(sites):
        site["seasons"] = site["seasons"][: 4 + min(i, 2)]
        for season in site["seasons"][3:]:
            for entry in season["months"]:
                entry["ndmi"] = {2021: 0.5, 2022: 0.9, 2023: 1.0}[season["year"]]
    report = season_backtest.evaluate("wheat", sites)
    assert len(calls) == 3 * 3 * 5
    for horizon in report["horizons"]:
        assert horizon["n"] == 15
        assert horizon["comparisons"]["growth"]["annual"] == pytest.approx(
            {"2021": 0.01, "2022": -0.05, "2023": -0.24}
        )
        for method, better in (("growth", 1), ("weather", 2)):
            comparison = horizon["comparisons"][method]
            assert comparison["years_better"] == better
            gains = []
            for year in report["years"]:
                cases = [r for r in horizon["rows"] if r["year"] != year]
                gains.append(
                    sum(
                        (r[method] - r["actual"]) ** 2 - (r["trajectory"] - r["actual"]) ** 2
                        for r in cases
                    )
                    / len(cases)
                )
            assert comparison["min_without_year"] == pytest.approx(min(gains))
            assert comparison["max_without_year"] == pytest.approx(max(gains))


def test_one_year_cannot_be_omitted_and_ties_are_not_gains(panel):
    sites, _, _ = panel
    for site in sites:
        site["seasons"] = site["seasons"][:4]
        for entry in site["seasons"][-1]["months"]:
            entry["ndmi"] = entry["ndvi"]
    for horizon in season_backtest.evaluate("wine", sites)["horizons"]:
        assert horizon["comparisons"]["growth"] == dict(
            annual={"2021": 0.0}, years_better=0, min_without_year=None, max_without_year=None
        )


def test_no_future_month_or_future_label_enters_a_forecast(panel):
    sites, rows, _ = panel
    before = season_backtest.evaluate("wheat", sites)["horizons"]
    for entry in sites[0]["seasons"][4]["months"][3:]:
        entry["ndmi"] = 0.1  # June, July and August 2022
    for m in (6, 7, 8):
        rows["02", 2025, m]["y"] ^= 1
    after = season_backtest.evaluate("wheat", sites)["horizons"]
    for left, right in zip(before, after, strict=True):
        for old, new in zip(left["folds"], right["folds"], strict=True):
            for method, model in old["models"].items():
                current = new["models"][method]
                exposed = method == "trajectory" and left["month"] == 8
                assert (model["model_sha256"] != current["model_sha256"]) == (
                    exposed and old["year"] >= 2024
                )
                assert (model["test_x_sha256"] != current["test_x_sha256"]) == (
                    exposed and old["year"] == 2022
                )
    assert after[2]["rows"][6]["trajectory"] == 0.1


def test_insufficient_or_single_class_training(panel):
    sites, rows, calls = panel
    assert season_backtest.evaluate("wine", sites[:1])["horizons"] == []
    assert not calls
    assert season_backtest.evaluate("wine", sites[:4])["years"] == [2022, 2023, 2024, 2025]
    for r in rows.values():
        r["y"] = 0
    report = season_backtest.evaluate("wine", sites)
    assert report["n"] == 0 and not report["horizons"] and report["warning"]


def test_malformed_campaigns_and_weather_windows(panel):
    sites, rows, _ = panel
    with pytest.raises(ValueError, match="Département"):
        season_backtest.evaluate("wine", sites + sites[:1])
    months = sites[0]["seasons"][0]["months"]
    for bad in (dict(ndvi=float("nan")), dict(ndmi=1.1), dict(month=4), dict(month=2)):
        original = months[0]
        months[0] = original | bad
        with pytest.raises(ValueError):
            season_backtest.evaluate("wine", sites)
        months[0] = original
    rows["01", 2021, 6]["observed_through"] = "2021-05-01"
    with pytest.raises(ValueError, match="fenêtre"):
        season_backtest.evaluate("wine", sites)
