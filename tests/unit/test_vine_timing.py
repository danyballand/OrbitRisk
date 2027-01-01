"""Small, offline vineyard calendars. No call to the embedded data or the providers."""

from copy import deepcopy
from datetime import date

import pytest

from orbitrisk.timeseries import vine_timing as timing

MAY = date(2025, 5, 1)
JULY = date(2025, 7, 1)


def _shot(year, month, *, position=0, half=1):
    stamp = date(year, month, 7 if half == 1 else 25).isoformat()
    return dict(
        month=month,
        half=half,
        date=stamp,
        available=stamp,
        key=f"{stamp}-{position}",
        sha256="a" * 64,
        position=position,
        transform=[20, 0, 1000, 0, -20, 1000],
        status="ok",
        pixels=100,
        valid_pixels=65,
        ndvi=month / 10,
        ndmi=-month / 20,
    )


def _record(code="33", year=2025):
    return dict(
        department=code,
        year=year,
        mask_year=year - 2,
        windows=[
            dict(position=0, pixels=100, parcels=4, shots=[_shot(year, m) for m in range(3, 7)]),
            dict(position=1, pixels=0, parcels=0, shots=[]),
            dict(position=2, pixels=21, parcels=2, shots=[]),
        ],
    )


def test_late_versions_and_future_months_are_unobservable_even_when_clearest():
    record = _record()
    march, april, may, june = record["windows"][0]["shots"]
    april.update(available=JULY.isoformat(), valid_pixels=100, ndvi=float("nan"))
    may.update(available=None, valid_pixels=100, ndmi=2)
    july = timing.project(record, JULY)
    assert july["mask_year"] == 2023
    assert (july["parcels"], july["pixels"], july["windows"]) == (6, 121, 2)
    assert [m["month"] for m in july["months"]] == [3, 4, 5]
    assert july["months"][0]["key"] == march["key"]
    for unavailable in july["months"][1:]:
        assert unavailable["shots"] == unavailable["visible"] == 0
        for key in ("key", "date", "position", "available", "ndvi", "ndmi", "transform"):
            assert unavailable[key] is None
    assert timing._missing(july)
    june.update(ndvi=84, date="invalid")
    assert timing.project(record, JULY) == july
    with pytest.raises(ValueError, match="dernier mois"):
        timing._sample({}, july)


def test_preview_does_not_determine_mean_and_the_latest_used_version_is_carried():
    record = _record()
    early, april, may, _ = record["windows"][0]["shots"]
    april.update(status="cloudy", valid_pixels=4, ndvi=None, ndmi=None)
    early.update(available="2025-06-30")
    record["windows"][0]["shots"].append(_shot(2025, 3, half=2) | dict(ndvi=0.6))
    neighbour = _shot(2025, 3, position=1) | dict(ndvi=0.9, valid_pixels=100)
    record["windows"][1].update(pixels=100, parcels=1, shots=[neighbour])
    view = timing.project(record, JULY)
    march = view["months"][0]
    assert march["key"] == neighbour["key"] and march["position"] == 1
    assert march["windows"] == 2 and march["shots"] == 3 and march["ndvi"] == pytest.approx(0.6)
    assert view["months"][1]["visible"] == 1 and not view["months"][1]["shots"]
    base = dict(department="33", year=2025, x={"temp_c": 15}, available="2025-05-31")
    sample = timing._sample(base, view)
    assert sample["months"] == [3, 5] and sample["available"] == "2025-06-30"
    assert sample["x"] == pytest.approx(
        dict(temp_c=15, ndvi=may["ndvi"], ndmi=may["ndmi"], mean_ndvi=0.55, mean_ndmi=-0.2)
    )
    assert base["x"] == {"temp_c": 15}
    first = timing._sample(base | dict(available="2025-03-31"), timing.project(record, MAY))
    assert set(first["x"]) == {"temp_c", "ndvi", "ndmi"}
    assert first["x"]["ndvi"] == pytest.approx(0.75)


def test_eligible_windows_depend_on_the_mask_even_if_only_later_shots_exist():
    record = _record()
    centre = record["windows"][0]
    centre.update(shots=[], pixels=24)
    small = timing.project(record, MAY)
    assert small["eligible_windows"] == 0 and "25" in timing._missing(small)
    centre["pixels"] = 25
    before = timing.project(record, MAY)
    assert before["eligible_windows"] == 1 and "image" in timing._missing(before)
    centre["shots"].append(_shot(2025, 6) | dict(pixels=25, valid_pixels=25))
    assert timing.project(record, MAY) == before
    assert not timing._missing(timing.project(record, date(2025, 8, 1)))


def test_mismatched_register_and_temporal_windows_are_rejected():
    record = _record()
    for cutoff in (date(2024, 5, 1), date(2025, 7, 2), date(2025, 9, 1)):
        with pytest.raises(ValueError):
            timing.project(record, cutoff)
    with pytest.raises(ValueError):
        timing.project(record | dict(mask_year=2024), MAY)
    with pytest.raises(ValueError):
        timing.project(record | dict(windows=record["windows"][::-1]), MAY)
    march = record["windows"][0]["shots"][0]
    for changes in (dict(available="2025-03-01"), dict(half=2), dict(ndvi=1.1), dict(position=2)):
        copy = deepcopy(record)
        copy["windows"][0]["shots"][0].update(changes)
        with pytest.raises(ValueError):
            timing.project(copy, MAY)
    record["windows"][0]["shots"].append(march)
    with pytest.raises(ValueError, match="Quinzaine"):
        timing.project(record, MAY)


def _case(actual, risks):
    return dict(
        actual=actual,
        issues=[
            dict(
                horizon=h,
                satellite=dict(
                    probabilities=None if p is None else dict(vines=p, frequency=0.2, weather=0.1)
                ),
            )
            for h, p in zip(timing.HORIZONS, risks, strict=True)
        ],
    )


def test_common_cohort_and_first_alert_are_scored_only_after_the_last_issue():
    cases = [
        _case(1, [0.5, 0.9, 0.6, 0.8]),
        _case(0, [0.1, 0.5, 0.5, 0.1]),
        _case(1, [0.3, 0.3, 0.3, 0.4]),
        _case(1, [0.7, 0.8, 0.8, None]),
        _case(None, [0.8, 0.7, 0.6, 0.5]),
    ]
    scores = timing.summary(cases, "satellite")
    assert [s["first_tp"] for s in scores] == [1, 0, 0, 0]
    assert [s["first_fp"] for s in scores] == [0, 1, 0, 0]
    assert [s["all"]["predicted"] for s in scores] == [5, 5, 5, 4]
    assert [s["all"]["n"] for s in scores] == [4, 4, 4, 3]
    assert all(s["all"]["methods"]["vines"]["unverified_alerts"] == 1 for s in scores)
    assert all((s["common"]["n"], s["common"]["positives"]) == (3, 2) for s in scores)
    june = scores[1]["common"]["methods"]["vines"]
    assert june["tp"] == june["fp"] == june["fn"] == 1
    assert june["brier"] == pytest.approx((0.1**2 + 0.5**2 + 0.7**2) / 3)
    empty = timing.summary([cases[-1]], "satellite")
    assert all(s["common"]["methods"]["vines"]["brier"] is None for s in empty)
    cases[0]["issues"].reverse()
    with pytest.raises(ValueError, match="Échéances"):
        timing.summary(cases, "satellite")


def _trial():
    def sample(code, year):
        return dict(
            department=code,
            year=year,
            station="07510",
            available=f"{year}-03-31",
            x={k: int(code) + year - 2020 for k in timing.spring.WEATHER},
        )

    train = [
        sample(c, y) | dict(y=i % 2)
        for y in (2022, 2023)
        for i, c in enumerate(("11", "34", "84", "51", "21", "07", "16"))
    ]
    test = sample("33", 2025)
    land = {
        f"{r['department']}-{r['year']}": _record(r["department"], r["year"])
        for r in [*train, test]
    }
    # One training image predates the forecast but its version does not.
    land["11-2022"]["windows"][0]["shots"][0]["available"] = "2025-05-01"
    folds, rows = [], []
    for h in timing.HORIZONS:
        cutoff = date(2025, h, 1).isoformat()
        folds.append(dict(as_of=cutoff, region="75", horizon=h, train=train, test=[test]))
        rows.append(
            dict(
                department="33",
                year=2025,
                horizon=h,
                as_of=cutoff,
                actual=1,
                change_pct=-12,
                area_year=2022,
                area_ha=100,
                rain_coverage_pct=100,
                features=test["x"],
                available=test["available"],
                train_n=12,
                last_year=2023,
                reason=None,
                probabilities=dict(weather=0.38, frequency=0.4),
            )
        )
    return [dict(code="33", region="75")], land, rows, folds


def test_holdout_and_test_yields_cannot_alter_the_fitted_models(monkeypatch):
    pytest.importorskip("sklearn")
    monkeypatch.setattr(timing.coverage, "YEARS", (2025,))
    sites, land, rows, folds = _trial()
    original, audits = timing.compare(sites, land, rows, folds)
    assert [a["train_n"] for a in audits] == [11, 12, 12, 12]
    for a in audits:
        assert all(t["available"] < a["as_of"] and t["department"] != "16" for t in a["train"])
        assert "y" not in a["test"][0]
        assert ("mean_ndvi" in a["models"]["vines"]["features"]) == (a["horizon"] > 5)
    for r in rows:
        r.update(actual=0, change_pct=32)
    for t in folds[0]["train"]:
        if t["department"] == "16":
            t["y"] = 1 - t["y"]
    changed, second = timing.compare(sites, land, rows, folds)
    assert audits == second
    assert (
        original["sites"][0]["seasons"][0]["issues"] == changed["sites"][0]["seasons"][0]["issues"]
    )
    assert original["summary"]["satellite"][0]["common"]["positives"] == 1
    assert changed["summary"]["satellite"][0]["common"]["positives"] == 0


@pytest.mark.parametrize("key", ["11-2022", "33-2025"])
def test_site_and_campaign_must_match_the_record_key_in_both_groups(key):
    sites, land, rows, folds = _trial()
    for replacement in (_record("51", land[key]["year"]), _record(land[key]["department"], 2019)):
        with pytest.raises(ValueError, match="Site ou année"):
            timing.compare(sites, land | {key: replacement}, rows, folds)


def test_abstentions_and_inconsistent_outcomes_are_separate(monkeypatch):
    monkeypatch.setattr(timing.coverage, "YEARS", (2025,))
    sites, _, rows, folds = _trial()
    result, audits = timing.compare(sites, {}, rows, folds)
    assert not audits and not result["sites"][0]["vineyard"]
    issues = result["sites"][0]["seasons"][0]["issues"]
    assert all(i["satellite"]["reason"] and i["weather"]["probabilities"] for i in issues)
    with pytest.raises(ValueError, match="dupliquée"):
        timing.compare(sites, {}, rows + [rows[0]], folds)
    rows[-1]["actual"] = 0
    with pytest.raises(ValueError, match="Rendements"):
        timing.compare(sites, {}, rows, folds)


def test_matched_masks_share_dates_and_exclude_neighbours_and_one_sided_observations():
    pytest.importorskip("sklearn")
    _, land, rows, folds = _trial()
    for record in land.values():
        for shot in record["windows"][0]["shots"]:
            shot["fixed"] = dict(status="ok", ndvi=0.1, ndmi=0.2)
    centre, neighbour, _ = land["33-2025"]["windows"]
    march, april, may, _ = centre["shots"]
    march["fixed"].update(status="cloudy", ndvi=None, ndmi=None)
    april.update(status="cloudy", valid_pixels=5, ndvi=None, ndmi=None)
    # A clear neighbour cannot replace either central observation.
    neighbour.update(pixels=100, parcels=4, shots=[_shot(2025, m, position=1) for m in (3, 4)])
    # Only the first half of May was available for the July forecast.
    centre["shots"].append(
        _shot(2025, 5, half=2)
        | dict(ndvi=0.1, fixed=dict(status="ok", ndvi=0.7, ndmi=0.3), available="2025-07-01")
    )
    predictions, logs = timing.matched_masks(land, folds, rows)
    assert [r["horizon"] for r in predictions] == [7, 8]
    assert all(
        set(r["probabilities"]) == {"weather", "fixed", "lagged", "frequency"} for r in predictions
    )
    july, august = [a["test"][0] for a in logs]
    assert july["months"] == [5] and august["months"] == [5, 6]
    assert july["x"]["mean_ndvi"] == may["ndvi"] and july["x"]["mean_fixed_ndvi"] == 0.1
    assert august["x"]["mean_ndvi"] == pytest.approx((0.3 + 0.6) / 2)
    assert august["x"]["mean_fixed_ndvi"] == pytest.approx((0.4 + 0.1) / 2)
