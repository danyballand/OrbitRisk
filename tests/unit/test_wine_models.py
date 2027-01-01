"""Refits on the exact phase 38 samples and independent checks of median substitutions."""

import hashlib
import json
from copy import deepcopy
from statistics import median
from zipfile import ZipFile

import pytest

from orbitrisk.catalog import wine_calendar
from orbitrisk.timeseries import wine_models as models

pytest.importorskip("sklearn")


@pytest.fixture(scope="module")
def cohorts():
    result = {}
    with ZipFile(wine_calendar.SNAPSHOT) as archive:
        for panel in ("weather", "satellite"):
            folds = json.loads(archive.read(panel + "_folds.json"))
            for h in (5, 8):
                cohort = max((f for f in folds if f["horizon"] == h), key=lambda f: len(f["test"]))
                assert len(cohort["test"]) >= 2
                result[panel, h] = cohort
    return result


@pytest.mark.parametrize("panel,reference", [("weather", "weather"), ("satellite", "vines")])
@pytest.mark.parametrize("h", [5, 8])
def test_original_logit_and_training_only_references(cohorts, panel, reference, h):
    f = cohorts[panel, h]
    original = deepcopy(f)
    rows, audit = models.fit(f, panel)
    assert f == original
    assert len(rows) == len(f["test"]) and audit["features"] == f["models"][reference]["features"]
    for field in ("mean", "scale", "coef", "intercept"):
        assert audit["models"]["logit"][field] == pytest.approx(f["models"][reference][field])
    raw = json.dumps(f["train"], sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    assert audit["train_sha256"] == hashlib.sha256(raw).hexdigest()
    assert (
        audit["models"]["forest"]["random_state"] == audit["models"]["boost"]["random_state"] == 39
    )
    assert audit["train_positives"] == sum(t["y"] for t in f["train"])
    assert "train" not in audit and "test" not in audit
    expected = {
        site["code"]: i[panel]["probabilities"][reference]
        for site in wine_calendar.report()["sites"]
        if site["region"] == f["region"]
        for season in site["seasons"]
        for i in season["issues"]
        if i["as_of"] == f["as_of"] and i[panel]["probabilities"]
    }
    assert {r["department"] for r in rows} == expected.keys()
    for r, t in zip(rows, f["test"], strict=True):
        assert r["department"] == t["department"] and r["x"] == t["x"]
        assert r["probabilities"]["frequency"] == f["frequency"]
        assert r["probabilities"]["logit"] == pytest.approx(expected[r["department"]], abs=1e-12)
        assert tuple(r["probabilities"]) == models.METHODS
        assert set(r["effects"]) == {"logit", "forest", "boost"}
        assert all(0 <= p <= 1 for p in r["probabilities"].values())
        assert r["reference"] == audit["reference"]
        assert set(r["reference"]) == set(models.groups(panel, h))
        baseline = {k: v for group in r["reference"].values() for k, v in group.items()}
        assert baseline == {k: median(s["x"][k] for s in f["train"]) for k in r["x"]}
    json.dumps([rows, audit], allow_nan=False)


def test_all_group_effects_equal_joint_replacement_in_held_out_rows(cohorts):
    f = cohorts["satellite", 8]
    rows, _ = models.fit(f, "satellite")
    assert rows[0]["reference"].keys() == models.GROUPS.keys()
    for group, keys in models.GROUPS.items():
        replacement = deepcopy(f)
        for t in replacement["test"]:
            t["x"].update({k: median(s["x"][k] for s in f["train"]) for k in keys})
        neutral, _ = models.fit(replacement, "satellite")
        for r, n in zip(rows, neutral, strict=True):
            for method in models.METHODS[1:]:
                assert n["effects"][method][group] == pytest.approx(0, abs=1e-12)
                assert r["effects"][method][group] == pytest.approx(
                    r["probabilities"][method] - n["probabilities"][method], abs=1e-12
                )
    assert models.groups("satellite", 5)["moisture"] == ("ndmi",)
    assert models.groups("satellite", 5)["vegetation"] == ("ndvi",)


def test_test_outcomes_and_neighbouring_test_values_never_affect_another_prediction(cohorts):
    f = deepcopy(cohorts["weather", 5])
    before, audit = models.fit(f, "weather")
    for t in f["test"]:
        t.update(actual=1, y=1, change_pct=-100)
    assert models.fit(f, "weather") == (before, audit)
    f["test"][-1]["x"]["rain_mm"] += 1000
    after, after_audit = models.fit(f, "weather")
    assert before[:-1] == after[:-1]
    assert audit == after_audit


@pytest.mark.parametrize("part", ["train", "test"])
@pytest.mark.parametrize(
    "issue",
    [
        "duplicate",
        "region",
        "year",
        "available",
        "mask",
        "months",
        "nan",
        "target",
        "missing",
        "invalid_index",
        "wrong_order",
    ],
)
def test_contaminated_inputs_refused_before_fitting(cohorts, part, issue):
    f = deepcopy(cohorts["satellite", 8])
    r = f[part][0]
    if issue == "duplicate":
        f[part].append(r.copy())
    elif issue == "region":
        other = "train" if part == "test" else "test"
        r["department"] = f[other][0]["department"]
    elif issue == "year":
        r["year"] = int(f["as_of"][:4]) - 1
    elif issue == "available":
        r["available"] = f["as_of"]
    elif issue == "mask":
        r["mask_year"] = r["year"] - 1
    elif issue == "months":
        r["months"] = [3, 5, 7]
    elif issue == "nan":
        r["x"]["temp_c"] = float("nan")
    elif issue == "target":
        r["x"]["actual"] = 1
    elif issue == "missing":
        del r["x"]["mean_ndvi"]
    elif issue == "invalid_index":
        r["x"]["ndmi"] = 1.01
    elif issue == "wrong_order":
        r["months"] = [5, 4, 6]
    with pytest.raises(ValueError):
        models.fit(f, "satellite")


def test_failed_folds_and_alternate_panels_cannot_be_substituted(cohorts):
    f = cohorts["weather", 5]
    for changes in (
        dict(reason="Pas de données"),
        dict(horizon=6),
        dict(train_n=1),
        dict(last_year=2025),
        dict(train_years=[]),
        dict(test=[]),
    ):
        with pytest.raises(ValueError):
            models.fit(f | changes, "weather")
    for panel in ("satellite", "other"):
        with pytest.raises(ValueError):
            models.fit(f, panel)
