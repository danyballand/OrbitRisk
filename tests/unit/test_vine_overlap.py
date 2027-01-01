import numpy as np
import pytest

from orbitrisk.catalog import fields, vine_overlap


def test_all_ten_centres_contribute_even_without_usable_images():
    rows = vine_overlap.overlap()
    assert len(rows) == 55
    rows = {(r["year"], r["department"]): r for r in rows}
    assert len(rows) == 55
    for year in range(2021, 2026):
        group = rows[year, "all"]
        centres = [rows[year, c] for c in vine_overlap.CENTRES]
        for panel in ("fixed", "lagged"):
            totals = group[panel]
            for k in ("proxy_pixels", "current_pixels", "intersection_pixels", "union_pixels"):
                assert totals[k] == sum(s[panel][k] for s in centres)
            for ratio, denominator in [
                ("precision", "proxy_pixels"),
                ("recall", "current_pixels"),
                ("iou", "union_pixels"),
            ]:
                assert totals[ratio] == totals["intersection_pixels"] / totals[denominator]
        assert group["fixed"]["proxy_pixels"] == 23095
        for metric, delta in group["differences_pp"].items():
            assert delta == pytest.approx((group["lagged"][metric] - group["fixed"][metric]) * 100)
    assert rows[2025, "all"]["fixed"]["intersection_pixels"] == 15859
    assert rows[2025, "all"]["lagged"]["intersection_pixels"] == 18518
    gironde = rows[2025, "33"]
    assert gironde["lagged"]["precision"] == 1274 / 1763
    assert gironde["fixed"]["precision"] == 1197 / 2957
    assert rows[2024, "33"]["differences_pp"]["recall"] < 0


def test_missing_denominators_are_distinct_from_zero_intersections():
    empty = np.zeros((2, 2), dtype=bool)
    full = ~empty
    row = vine_overlap._row("33", 2024, empty, full, empty)
    assert row["lagged"]["precision"] == 0 and row["lagged"]["iou"] == 0
    assert row["lagged"]["recall"] is None
    assert row["differences_pp"] == dict(precision=None, recall=None, iou=None)
    row = vine_overlap._row("33", 2024, empty, full, full)
    assert row["differences_pp"] == dict(precision=None, recall=100, iou=100)


def test_comparison_rejects_misaligned_campaigns(monkeypatch):
    sites = fields.report("wine")["sites"]
    first = sites[0]
    seasons = first["seasons"]
    altered = first | {"seasons": [*seasons[:-1], seasons[-1] | {"crs": 4326}]}
    monkeypatch.setattr(fields, "report", lambda crop: dict(sites=[altered, *sites[1:]]))
    with pytest.raises(ValueError, match="grilles"):
        vine_overlap.overlap()
