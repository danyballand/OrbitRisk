"""Verify the June 2019 wheat replay against the actual departmental observations."""

import pytest

from orbitrisk.timeseries import backtest, phenology_features, phenology_models

HELD = set(backtest.REGIONS["24"])


@pytest.fixture(scope="module")
def wheat():
    pytest.importorskip("sklearn")
    return phenology_features.dataset("wheat", 6)


def replay(data):
    rows, audit = phenology_models.replay("wheat", 6, data, "24", 2019)
    assert len(rows) == len({r["department"] for r in rows}) > 0
    return {r["department"]: r for r in rows}, audit


def test_held_region_and_unavailable_harvests_cannot_influence_any_model(wheat):
    eligible = [r for r in wheat["rows"] if r["eligible"]]
    train = [r for r in eligible if r["department"] not in HELD and r["year"] <= 2017]
    test = {r["department"] for r in eligible if r["department"] in HELD and r["year"] == 2019}
    original, audit = replay(wheat)
    assert set(audit["train_departments"]) == {r["department"] for r in train}
    assert set(audit["train_years"]) == {2015, 2016, 2017}
    assert audit["last_year"] == 2017
    assert audit["train_n"] == len(train)
    assert set(audit["test_departments"]) == set(original) == test
    frequency = sum(r["y"] for r in train) / len(train)

    # Flip all local targets, including the actual test outcomes, and every
    # other target from the embargoed season onward. Leave observations intact.
    poisoned = [
        dict(r, y=1 - r["y"])
        if r["eligible"] and (r["department"] in HELD or r["year"] >= 2018)
        else r
        for r in wheat["rows"]
    ]
    changed, changed_audit = replay(dict(wheat, rows=poisoned))
    assert changed_audit["train_sha256"] == audit["train_sha256"]
    assert changed_audit["models"] == audit["models"]
    assert set(changed) == test
    for code, row in original.items():
        other = changed[code]
        assert other["actual"] == 1 - row["actual"]
        assert other["frequency"] == row["frequency"] == frequency
        assert other["train_n"] == row["train_n"] == len(train)
        assert set(row["predictions"]) == {"base", "calendar", "trajectory", "blend"}
        assert all(0 <= score <= 1 for score in row["predictions"].values())
        assert other["predictions"] == row["predictions"]


def test_late_publication_of_any_of_the_six_harvests_excludes_the_target(wheat):
    # Give a different department a delayed release for each of 2012–2017.
    # These are the six harvests needed to label 2017. Older training targets
    # may also use the affected release. A seventh department is on time.
    candidates = [
        r["department"]
        for r in wheat["rows"]
        if r["eligible"] and r["year"] == 2017 and r["department"] not in HELD
    ]
    delayed = dict(zip(candidates[:6], range(2012, 2018), strict=True))
    dated, excluded = [], []
    for r in wheat["rows"]:
        code, year = r["department"], r["year"]
        if delayed.get(code) == year:
            dated.append(dict(r, notice="2019-06-02"))
        elif code == candidates[6] and year == 2017:
            dated.append(dict(r, notice="2019-06-01"))
        else:
            dated.append(r)
        affected = code in delayed and year - 5 <= delayed[code] <= year <= 2017
        excluded.append(dict(r, eligible=False) if affected else r)

    actual, audit = replay(dict(wheat, rows=dated))
    expected, reference = replay(dict(wheat, rows=excluded))
    count = sum(
        r["eligible"] and not s["eligible"] for r, s in zip(wheat["rows"], excluded, strict=True)
    )
    assert audit["late"] == count >= 6
    assert audit["train_n"] == reference["train_n"]
    assert audit["train_sha256"] == reference["train_sha256"]
    assert actual == expected
