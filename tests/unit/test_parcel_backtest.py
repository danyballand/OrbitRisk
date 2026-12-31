"""Synthetic paired May scenes and labels, using the real folds and score computations."""

import json

import pytest

from orbitrisk.catalog import training as catalog
from orbitrisk.timeseries import forecast_models, parcel_backtest, training


@pytest.fixture
def panel(monkeypatch):
    codes = ["01", "02", "03", "04", "05", "06"]
    sites, modis, rows, calls = [], {}, {}, []
    for i, code in enumerate(codes):
        scenes = []
        sites.append(dict(department=code, name=f"Site {i}", lon=i, lat=48, scenes=scenes))
        for year in range(2013, 2026):
            rows[code, year] = dict(
                id=f"{code}-{year}",
                department=code,
                year=year,
                notice=f"{year + 1}-05-15",
                as_of=f"{year}-07-01",
                observed_through=f"{year}-05-31",
                x={"temp_c": 0.2, "ignored": 999},
                y=(i + year) % 2,
                eligible=True,
                reasons=[],
            )
            if year >= 2018:
                # The panel deliberately has no April values and no NDVI delta.
                modis[code, year, 5] = dict(ndvi=0.4, samples=10, coverage=70)
                scenes.append(
                    dict(year=year, date=f"{year}-05-31", eligible=True, ndvi=0.6, crop_ndvi=0.8)
                )

    def build(options):
        assert options.features == "weather" and options.as_of == 7
        assert options.target == "drop_10"
        return dict(
            rows=list(rows.values()),
            features=[dict(key="temp_c")],
            environment_sha256="environment",
            harvest_sha256="harvest",
        )

    def fit(target, features, train):
        calls.append(train)
        assert all(list(r["x"]) == features for r in train)
        return dict(target=target, features=features, sklearn_version="test")

    def predict(model, x):
        return dict(linear=0.999, forest=x[model["features"][-1]])

    monkeypatch.setattr(training, "build", build)
    monkeypatch.setattr(
        catalog, "load", lambda: catalog.Archive({"ndvi": modis}, {}, "environment")
    )
    monkeypatch.setattr(forecast_models, "fit", fit)
    monkeypatch.setattr(forecast_models, "predict", predict)
    return sites, modis, rows, calls


def test_five_folds_share_cohorts_and_score_forests_only(panel):
    sites, _, _, calls = panel
    report = parcel_backtest.run("wheat", sites)
    assert report["years"] == [2021, 2022, 2023, 2024, 2025]
    assert report["n"] == 30 and report["positives"] == 15
    assert len(calls) == 20
    for i, fold in enumerate(report["folds"]):
        assert fold["first_year"] == 2018 and fold["last_year"] == fold["year"] - 2
        assert fold["cutoff"] == f"{fold['year']}-07-01"
        assert fold["train_n"] == 6 * (i + 2)
        assert fold["paired_n"] == fold["test_n"] == 6
        assert fold["unpaired"] == 0 and fold["unknown_included"] == 0
        for train in calls[4 * i : 4 * i + 4]:
            assert [r["id"] for r in train] == fold["train_ids"]
            assert all(2018 <= r["year"] <= fold["year"] - 2 for r in train)
        assert len({m["train_sha256"] for m in fold["models"].values()}) == 4
        assert report["annual"][str(fold["year"])]["crop"]["brier"] == pytest.approx(0.34)
    assert report["rows"][0] == dict(
        year=2021,
        department="01",
        actual=1,
        baseline=0.5,
        weather=0.2,
        department_ndvi=0.4,
        local=0.6,
        crop=0.8,
    )
    for key, loss in dict(
        baseline=0.25, weather=0.34, department=0.26, local=0.26, crop=0.34
    ).items():
        result = report["scores"][key]
        assert result["n"] == 30 and result["brier"] == pytest.approx(loss)
        assert result["tp"] + result["fn"] == 15
    assert report["scores"]["crop"]["fp"] == 15
    assert report["scores"]["department"]["fn"] == 15
    json.dumps(report, allow_nan=False)
    assert report == parcel_backtest.run("wheat", sites[::-1])


def test_pairing_notices_missing_pixels_and_excluded_tests(panel):
    sites, modis, rows, calls = panel
    # The 2013 label is only used in the five-year reference for 2018.
    rows["01", 2013]["notice"] = "2021-07-02"
    rows["02", 2014]["notice"] = None
    modis["03", 2018, 5]["coverage"] = 69
    modis["04", 2021, 5]["samples"] = 9
    sites[0]["scenes"][3]["eligible"] = False
    sites[1]["scenes"][3]["crop_ndvi"] = None
    rows["03", 2021].update(eligible=False, reasons=["yield"], y=None)
    report = parcel_backtest.run("wine", sites)
    first, second = report["folds"][:2]
    assert (first["late"], first["unknown_included"], first["train_n"]) == (1, 2, 10)
    assert first["test_ids"] == ["05-2021", "06-2021"]
    for train in calls[:4]:
        assert len(train) == 10
        assert not {r["id"] for r in train} & {"01-2018", "03-2018"}
    assert "01-2018" in second["train_ids"]
    assert report["exclusions"] == {"modis": 2, "sentinel": 1, "ndvi_missing": 1, "yield": 1}
    assert report["n"] == 26 and all(s["n"] == 26 for s in report["scores"].values())


def test_changes_only_affect_the_relevant_method_and_future_fits(panel):
    sites, _, rows, _ = panel
    before = parcel_backtest.run("wheat", sites)
    sites[0]["scenes"][4]["crop_ndvi"] = 0.1  # 2022
    rows["02", 2025]["y"] = 1 - rows["02", 2025]["y"]
    after = parcel_backtest.run("wheat", sites)
    for old, new in zip(before["folds"], after["folds"], strict=True):
        for method, model in old["models"].items():
            updated = new["models"][method]
            assert (updated["model_sha256"] != model["model_sha256"]) == (
                method == "crop" and old["year"] >= 2024
            )
            assert (updated["test_x_sha256"] != model["test_x_sha256"]) == (
                method == "crop" and old["year"] == 2022
            )
    assert before["rows"][6] | {"crop": 0.1} == after["rows"][6]
    assert before["scores"]["baseline"]["brier"] == after["scores"]["baseline"]["brier"]


def test_insufficient_training_or_unsupported_crop(panel):
    sites, _, rows, calls = panel
    assert parcel_backtest.run("maize", sites) is None
    assert parcel_backtest.run("wine", sites[:1]) is None
    assert not calls
    assert parcel_backtest.run("wine", sites[:4])["years"] == [2022, 2023, 2024, 2025]
    for r in rows.values():
        r["y"] = 0
    assert parcel_backtest.run("wine", sites) is None


def test_malformed_dates_duplicate_keys_and_invalid_values(panel):
    sites, _, rows, _ = panel
    with pytest.raises(ValueError, match="Département"):
        parcel_backtest.run("wheat", sites + sites[:1])
    scene = sites[0]["scenes"][0]
    for change in (
        dict(date="2018-06-01"),
        dict(date="2019-05-01"),
        dict(ndvi=float("nan")),
        dict(crop_ndvi=1.1),
    ):
        sites[0]["scenes"][0] = scene | change
        with pytest.raises(ValueError):
            parcel_backtest.run("wheat", sites)
    sites[0]["scenes"][0] = scene
    sites[0]["scenes"].append(scene)
    with pytest.raises(ValueError, match="Année"):
        parcel_backtest.run("wheat", sites)
    sites[0]["scenes"].pop()
    rows["01", 2018]["observed_through"] = "2018-06-30"
    with pytest.raises(ValueError, match="Fenêtre"):
        parcel_backtest.run("wheat", sites)
