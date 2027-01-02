"""Synthetic panels isolate country, campaign, calendar and model checks."""

import json
from math import fsum

import pytest

from orbitrisk.timeseries import global_transfer as model

COUNTRIES = ("ARG", "BRA", "CHN", "DEU", "EGY", "FRA", "IND", "JPN", "USA")


def row(iso, year, crop="wheat"):
    i = COUNTRIES.index(iso)
    t = year - 2019
    return dict(
        iso=iso,
        year=year,
        crop=crop,
        base=4.0 + 0.1 * i,
        x=dict(
            temp_c=t - 2,
            rain_mm=i * 15 - t * 6,
            peak_c=(t * i) % 5 - 2,
            deficit_mm=10 * (2 - t * i),
        ),
        through=f"{year}-05-31",
        as_of=f"{year}-06-01",
    )


def examples(crop="wheat", countries=5, years=5):
    return [
        row(iso, y, crop) | {"delta": (i + 1) * (y - 2021)}
        for i, iso in enumerate(COUNTRIES[:countries])
        for y in range(2024 - years, 2024)
    ]


def restore(features, params, clip):
    def score(value, i):
        return max(-clip, min(clip, (value - params["center"][i]) / params["scale"][i]))

    columns = params["columns"]
    values = [score(features[k], i) for i, k in enumerate(columns)]
    for left, right in params["interactions"]:
        values.append(
            score(values[columns.index(left)] * values[columns.index(right)], len(values))
        )
    return params["intercept"] + fsum(v * c for v, c in zip(values, params["coef"], strict=True))


@pytest.mark.parametrize("crop", model.INTERACTIONS)
def test_all_estimates_reproduced_from_serialized_parameters(crop):
    tests = [row("ARG", 2025, crop), row("FRA", 2025, crop)]
    out, audit = model.issue(examples(crop), tests, 2025, crop)
    assert list(out) == ["ARG", "FRA"]
    reloaded = json.loads(json.dumps(audit, allow_nan=False))
    for sample, fold in zip(tests, reloaded, strict=True):
        iso = sample["iso"]
        assert fold["iso"] == iso and fold["year"] == 2025 and fold["crop"] == crop
        assert fold["reason"] is None
        assert fold["years"] == list(range(2019, 2024))
        assert set(fold["countries"]) == set(COUNTRIES[:5]) - {iso}
        assert fold["n"] == (20 if iso == "ARG" else 25) and fold["pooled_n"] == 25
        assert tuple(out[iso]) == tuple(fold["models"]) == model.METHODS
        assert out[iso]["baseline"] == sample["base"]
        for method in ("weather", "specific", "pooled"):
            m = fold["models"][method]
            assert len(m["coef"]) == (2 if method == "weather" else 6)
            delta = restore(sample["x"], m, fold["clip"])
            assert out[iso][method] == pytest.approx(max(0, sample["base"] * (1 + delta / 100)))
    assert audit[0]["models"]["pooled"] == audit[1]["models"]["pooled"]
    assert audit[1]["models"]["specific"] == audit[1]["models"]["pooled"]


def test_foreign_fits_exclude_both_domestic_covariates_and_labels():
    tests = [row("ARG", 2025)]
    train = examples()
    result, audit = model.issue(train, tests, 2025, "wheat")
    for item in train:
        if item["iso"] == "ARG":
            item["delta"] = 95
            item["x"]["temp_c"] = -500
    other, revised = model.issue(train, tests, 2025, "wheat")
    for method in ("drift", "weather", "specific"):
        assert result["ARG"][method] == other["ARG"][method]
        assert audit[0]["models"][method] == revised[0]["models"][method]
    assert result["ARG"]["pooled"] != other["ARG"]["pooled"]


def test_changing_test_covariates_leaves_all_training_parameters_unchanged():
    tests = [row("ARG", 2025), row("BRA", 2025)]
    result, audit = model.issue(examples(), tests, 2025, "wheat")
    tests[1]["x"]["temp_c"] = -10000
    tests[1]["base"] = 900
    other, revised = model.issue(examples(), tests, 2025, "wheat")
    assert result["ARG"] == other["ARG"]
    assert audit == revised


def test_closed_form_one_variable_ridge_and_predicted_yield_clipping():
    train = examples(countries=4)
    test = row("FRA", 2025)
    for i, sample in enumerate([*train, test]):
        t = 1 if i % 2 == 0 else -1
        sample["x"] = dict(temp_c=t, rain_mm=0, peak_c=0, deficit_mm=0)
        if sample is not test:
            sample["delta"] = 10 * t
    out, _ = model.issue(train, [test], 2025, "wheat")
    change = 10 * 20 / (20 + model.PENALTY)
    for method in ("weather", "specific", "pooled"):
        assert out["FRA"][method] == pytest.approx(test["base"] * (1 + change / 100))
    for sample in train:
        sample["delta"] = 1000 if sample["x"]["temp_c"] > 0 else -100
    test["x"]["temp_c"] = -1000
    out, folds = model.issue(train, [test], 2025, "wheat")
    assert out["FRA"]["specific"] == 0
    params = folds[0]["models"]["specific"]
    assert restore(test["x"], params, model.CLIP) == pytest.approx(
        -3 * 100 * 20 / (20 + model.PENALTY)
    )


def test_underpowered_folds_abstain_independently():
    train = examples(countries=3)
    pred, folds = model.issue(train, [row("FRA", 2025), row("ARG", 2025)], 2025, "wheat")
    assert set(pred) == {"FRA"}
    assert folds[0]["n"] == 15 and folds[0]["reason"] is None
    assert folds[1]["reason"] and folds[1]["n"] == 10 and folds[1]["models"] == {}


@pytest.mark.parametrize(
    "train",
    [
        [],
        examples(countries=3)[:-1],
        examples(countries=2, years=8),
        examples(countries=8, years=2),
    ],
)
def test_three_independent_support_requirements(train):
    out, audit = model.issue(train, [row("USA", 2025)], 2025, "wheat")
    assert out == {} and audit[0]["models"] == {} and audit[0]["reason"]


def test_january_harvest_issued_in_december_of_previous_year():
    test = row("ARG", 2025) | dict(as_of="2024-12-01", through="2024-11-30")
    assert model.issue(examples(), [test], 2025, "wheat")[0]["ARG"]
    assert model.issue([], [], 2025, "wheat") == ({}, [])


@pytest.mark.parametrize(
    "change",
    [
        dict(as_of="2025-12-01"),
        dict(as_of="2024-11-01"),
        dict(as_of="2025-06-02"),
        dict(through="2025-06-01"),
        dict(through="2025-06-30"),
        dict(through="2025-02-29"),
        dict(through="20250531"),
        dict(base=0),
        dict(base=float("nan")),
        dict(base=True),
        dict(iso="FR"),
        dict(iso="frA"),
        dict(year=2024),
        dict(year=2025.0),
        dict(crop="rice"),
        dict(delta=0),
        dict(actual=None),
        dict(value=1),
        dict(x=None),
        dict(x={}),
    ],
)
def test_reject_inconsistent_or_contaminated_targets(change):
    with pytest.raises(ValueError):
        model.issue(examples(), [row("ARG", 2025) | change], 2025, "wheat")


@pytest.mark.parametrize(
    "change",
    [
        dict(temp_c=False),
        dict(rain_mm=float("inf")),
        dict(deficit_mm=None),
        dict(peak_c="2"),
        dict(actual=4),
    ],
)
def test_reject_incomplete_or_leaking_predictors(change):
    test = row("ARG", 2025)
    test["x"].update(change)
    with pytest.raises(ValueError):
        model.issue(examples(), [test], 2025, "wheat")


@pytest.mark.parametrize(
    "change",
    [
        dict(year=2024, as_of="2024-06-01", through="2024-05-31"),
        dict(year=2025, as_of="2025-06-01", through="2025-05-31"),
        dict(delta=-101),
        dict(delta=True),
        dict(delta=None),
        dict(through="2020-03-31"),
    ],
)
def test_reject_future_training_years_or_invalid_labels(change):
    train = examples()
    train[0].update(change)
    with pytest.raises(ValueError):
        model.issue(train, [row("FRA", 2025)], 2025, "wheat")


def test_reject_duplicate_country_year_and_unknown_crop():
    train = examples()
    test = row("ARG", 2025)
    for rows, tests, crop in [
        (train + train[:1], [test], "wheat"),
        (train, [test, test], "wheat"),
        ([], [], "unknown"),
    ]:
        with pytest.raises(ValueError):
            model.issue(rows, tests, 2025, crop)


def test_crop_pairs_are_fixed_and_unique_while_weather_specification_is_shared():
    fits = []
    for crop in model.INTERACTIONS:
        _, audit = model.issue(examples(crop), [row("ARG", 2025, crop)], 2025, crop)
        fits.append(audit[0]["models"])
    assert all(f["weather"] == fits[0]["weather"] for f in fits)
    assert len({json.dumps(f["specific"]["interactions"]) for f in fits}) == 5
