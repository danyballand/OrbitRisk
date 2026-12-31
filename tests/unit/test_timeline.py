import json

import numpy as np

from orbitrisk.catalog.transitions import aggregate
from orbitrisk.timeseries import climate, timeline


def test_gross_change_counts_both_directions_on_fixed_support():
    # The first block gains one built pixel and loses one. The second has
    # only one usable pixel. The third is exactly at 50% coverage.
    first = np.array([[7, 2, 7, 0, 2, 5], [2, 5, 0, 0, 1, 1]], dtype=np.uint8)
    last = np.array([[2, 7, 2, 7, 5, 2], [5, 5, 7, 7, 7, 1]], dtype=np.uint8)
    middle = first.copy()
    middle[1, 4] = 0
    inside = np.ones(first.shape, dtype=bool)
    inside[1, 5] = False
    area, changes = aggregate({2023: last, 2017: first, 2018: middle}, inside, 2)
    assert area.tolist() == [4, 1, 2]
    assert changes["built"]["2017-2023"] == [2, 0]
    assert changes["trees"]["2017-2023"] == [3, 2]
    assert changes["vegetation"]["2017-2023"] == [2, 0]
    assert changes["water"]["2017-2023"] == [0, 0]
    assert changes["built"]["2017-2018"] == [0, 0]


def test_climate_series_are_shared_and_surveys_are_not_interpolated(monkeypatch, tmp_path):
    monkeypatch.setattr(climate, "ROOT", tmp_path)
    months = [dict(soil=100, temp=15, rain=40, et=20) for _ in range(420)]
    months[-1]["soil"] = 50
    climate.cell(45, 0).write_text(json.dumps(dict(months=months, lat=45, lon=0, sha256="test")))
    towns = [
        dict(code=str(i), name="A", x=0, y=0, lat=45, lon=lon, path="", sha256="test")
        for i, lon in enumerate([0, 0.02, -1])
    ]
    surveys = {
        "0": dict(
            id=11, summary=dict(editions=[dict(year=2021, count=0), dict(year=2024, count=3)])
        )
    }
    output = timeline.series(towns, {}, surveys, None)
    a, b, c = output["rows"]
    assert a["cell"] == b["cell"] and c["cell"] is None
    assert len(output["cells"]) == 1
    annual = output["cells"][a["cell"]]["values"]
    assert annual["dry"][2025] == 1 and annual["dry"][2024] == 0
    assert annual["rain"][2025] == 480
    assert a["values"]["pool"] == {2021: 0, 2024: 3}
    assert "pool" not in b["values"]
    assert output["years"]["pool"] == [2021, 2024]
    assert "built" not in output["years"]
