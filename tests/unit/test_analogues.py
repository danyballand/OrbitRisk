import hashlib

import pytest
from fastapi.testclient import TestClient

from orbitrisk.api import auth
from orbitrisk.api.main import app
from orbitrisk.catalog.analogues import parse_csv
from orbitrisk.timeseries.analogues import Model, compare

URL = "/v2/analogues"
CSV = """\ufeffid;name;lat;lon;year;rain [mm];hot [j]
A;Alpha;48,5;-2;2000;0;0
A;Alpha;48,5;-2;2001;20;10
B;Bravo;48;2;2000;20;5
B;Bravo;48;2;2001;20;5
C;Charlie;45;3;2000;10;10
C;Charlie;45;3;2001;10;10
D;Delta;43;4;2000;30;20
D;Delta;43;4;2001;30;20
E;Echo;47;1;2000;10;
E;Echo;47;1;2001;;5
F;Foxtrot;47;0;2000;10;5
"""
PERIOD = dict(start=2000, end=2001)
RAIN = dict(key="rain", weight=10, low=5, high=10, tolerance=10)
HOT = dict(key="hot", weight=10, low=0, high=5, tolerance=5)
TARGET = dict(reference=None, baseline=PERIOD, period=PERIOD, criteria=[RAIN, HOT])


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(auth, "api_rate_limiter", auth.InMemoryRateLimiter())
    return TestClient(app, headers={"X-API-Key": "dev-orbitrisk-key"})


def test_authorization_and_station_reference(client):
    assert TestClient(app).post(URL, json={}).status_code == 401
    assert client.post(URL, json={}, headers={"X-API-Key": "invalid"}).status_code == 403
    response = client.post(URL, json={})
    assert response.status_code == 200
    data = response.json()
    assert data["model"]["reference"] == "51230002"
    assert data["targets"]["winkler"] == pytest.approx([1072.72] * 2)
    assert len(data["rows"]) == 15
    assert all(r["id"] != "51230002" for r in data["rows"])
    best = data["rows"][0]
    assert (best["name"], best["id"], best["rank"]) == ("Dinard", "35228001", 1)
    assert best["details"]["winkler"]["mean"] == pytest.approx(1094.515)
    assert [s["year"] for s in best["series"]] == list(range(1991, 2021))
    assert [(s["id"], s["missing"]) for s in data["excluded"]] == [("21527001", [2014, 2015])]


def test_intervals_ties_fixed_cohort_and_paired_years():
    sites = parse_csv(CSV).sites
    result = compare(sites, Model.model_validate(TARGET))
    rows = result["rows"]
    assert [(r["id"], r["score"], r["rank"]) for r in rows] == [
        ("A", 100, 1),
        ("B", 50, 2),
        ("C", 50, 2),
        ("D", 0, 4),
    ]
    assert [(s["id"], s["missing"]) for s in result["excluded"]] == [
        ("E", [2000, 2001]),
        ("F", [2001]),
    ]
    assert rows[0]["details"]["rain"]["within"] == 0  # Only the mean is within the interval.
    assert rows[0]["details"]["hot"]["within"] == 1
    assert rows[1]["details"]["rain"]["loss"] == 50
    assert [r["details"]["rain"]["rank_without"] for r in rows] == [1, 1, 3, 3]
    assert [r["details"]["hot"]["rank_without"] for r in rows] == [1, 3, 1, 3]
    reversed_rules = Model.model_validate(TARGET | dict(criteria=[HOT, RAIN]))
    assert compare(sites[::-1], reversed_rules)["rows"] == rows


def test_csv_replay_weights_and_disabled_criterion(client):
    digest = hashlib.sha256(CSV.encode()).hexdigest()
    query = dict(csv_data=CSV, sha256=digest)
    data = client.post(URL, json=query).json()
    assert data["catalog"]["metrics"]["rain"]["unit"] == "mm"
    assert data["catalog"]["sites"][0]["lat"] == 48.5
    assert data["targets"]["rain"] == [0, 0]
    assert client.post(URL, json=query | dict(csv_data=CSV + "\n")).status_code == 409
    model = TARGET | dict(criteria=[RAIN, HOT | dict(weight=30)])
    ranked = client.post(URL, json=query | dict(model=model)).json()
    assert [r["score"] for r in ranked["rows"]] == [100, 75, 25, 0]
    model = TARGET | dict(criteria=[RAIN, dict(key="hot", weight=0, tolerance=1)])
    ranked = client.post(URL, json=query | dict(model=model)).json()
    assert ranked["excluded"][0]["missing"] == [2001]
    assert "rank_without" not in ranked["rows"][0]["details"]["rain"]
    assert set(ranked["targets"]) == {"rain"}


def test_distance_to_nearest_bound_has_sign_and_scales_linearly():
    sites = parse_csv(
        "id,name,lat,lon,year,rain\na,Dry,10,20,2000,0\nb,Wet,10,30,2000,12.5\n"
    ).sites
    model = Model.model_validate(TARGET | dict(criteria=[RAIN], period=dict(start=2000, end=2000)))
    rows = compare(sites, model)["rows"]
    assert [(r["id"], r["details"]["rain"]["delta"], r["score"]) for r in rows] == [
        ("b", 2.5, 75),
        ("a", -5, 50),
    ]


@pytest.mark.parametrize(
    "change",
    [
        dict(weight=-1),
        dict(weight=101),
        dict(weight=True),
        dict(tolerance=0),
        dict(tolerance=-1),
        dict(low=None),
        dict(low=11),
        dict(key="hot"),
        dict(key="other"),
    ],
)
def test_invalid_criterion(client, change):
    model = TARGET | dict(criteria=[RAIN | change, HOT])
    assert client.post(URL, json=dict(csv_data=CSV, model=model)).status_code == 422


def test_invalid_models_and_incomplete_reference(client):
    reference = parse_csv(CSV).default.model_dump() | dict(baseline=PERIOD)
    for model in (
        TARGET | dict(criteria=[RAIN | dict(weight=0), HOT | dict(weight=0)]),
        TARGET | dict(reference="A"),
        TARGET | dict(period=dict(start=2001, end=2000)),
        TARGET | dict(period=dict(start=1999, end=2000)),
        reference | dict(reference="F"),
        reference | dict(reference="unknown"),
    ):
        assert client.post(URL, json=dict(csv_data=CSV, model=model)).status_code == 422


@pytest.mark.parametrize(
    "invalid",
    [
        "",
        CSV.replace("hot [j]", "rain"),
        CSV.replace("48,5", "91"),
        CSV.replace(";-2;", ";-181;"),
        CSV.replace("48,5", "nan"),
        CSV.replace("Alpha", "inconsistent", 1),
        CSV + CSV.splitlines()[1],
        CSV + 'A;"unterminated',
        CSV + "too;few;columns",
        CSV.replace(";20;10", ";inf;10"),
    ],
)
def test_invalid_csv(client, invalid):
    assert client.post(URL, json=dict(csv_data=invalid)).status_code == 422
