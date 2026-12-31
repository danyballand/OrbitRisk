from datetime import date

import pytest

from orbitrisk.catalog.harvest_calendar import calendar


def test_regional_wheat_observations_exclude_five_year_averages() -> None:
    result = calendar("wheat")
    assert result is not None
    assert (result["region"], result["name"]) == ("11", "Île-de-France")
    rows = result["records"]
    assert [(r["year"], r["date"], r["page"]) for r in rows] == [
        (2020, "2020-07-11", 1),
        (2021, "2021-07-27", 1),
        (2025, "2025-07-12", 3),
    ]
    assert rows[0]["url"] == rows[1]["url"] and "2021_08" in rows[0]["url"]
    for row in rows:
        assert row["url"].startswith("https://driaaf.ile-de-france.agriculture.gouv.fr/")
        assert date.fromisoformat(row["date"]).year == row["year"]


def test_maize_only_has_one_verified_harvest_median() -> None:
    result = calendar("maize")
    assert result is not None
    [record] = result["records"]
    assert record["date"] == "2025-10-09" and record["year"] == 2025
    assert record["url"].endswith("bilan_agricole_2025_idf.pdf") and record["page"] == 3


@pytest.mark.parametrize("crop", ["wine", "carrot", "potato", "unknown"])
def test_unobserved_crops_have_no_dates(crop: str) -> None:
    assert calendar(crop) is None
