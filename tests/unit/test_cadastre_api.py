import csv
import io
from contextlib import nullcontext

import pytest
from fastapi.testclient import TestClient

from orbitrisk.api import cadastre
from orbitrisk.api.main import app

URL = "/v2/cadastre/compare"
HEADERS = {"X-API-Key": "dev-orbitrisk-key"}
REQUEST = {"commune": "33423", "before": "2020-01-01", "after": "2022-01-01"}


def test_cadastre_requires_api_key():
    assert TestClient(app).post(URL, json=REQUEST).status_code == 401


@pytest.mark.parametrize(
    "change",
    [
        {"before": "2022-01-01"},
        {"min_area_m2": -1},
        {"area": {"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [[]]}}},
        {"layer": "roads"},
    ],
)
def test_bad_request(change):
    assert TestClient(app).post(URL, headers=HEADERS, json=REQUEST | change).status_code == 422


def test_comparison_formats_and_coverage_error(monkeypatch):
    psycopg = pytest.importorskip("psycopg")

    class Session:
        def execute(self, query):
            pass

    monkeypatch.setattr(psycopg, "connect", lambda *a, **kw: nullcontext(Session()))

    def fake(conn, request, **kwargs):
        if request.commune == "00000":
            raise cadastre.CoverageError("Missing edition")
        return {
            "type": "FeatureCollection",
            "metadata": {"net_m2": 3, "sources": [], "area": None},
            "features": [],
        }

    monkeypatch.setattr(cadastre, "compare", fake)
    client = TestClient(app)
    response = client.post(URL, headers=HEADERS, json=REQUEST)
    assert response.headers["content-type"] == "application/geo+json"
    assert response.json()["metadata"]["net_m2"] == 3
    summary = client.post(URL + "?format=csv", headers=HEADERS, json=REQUEST)
    assert summary.headers["content-type"].startswith("text/csv")
    assert next(csv.DictReader(io.StringIO(summary.text)))["net_m2"] == "3"
    assert client.post(URL, headers=HEADERS, json=REQUEST | {"commune": "00000"}).status_code == 409


def test_viewport_requires_auth_and_rejects_large_requests():
    client = TestClient(app)
    url = "/v2/cadastre/features"
    params = dict(
        commune="33281",
        edition="2025-12-01",
        layer="batiments",
        west=-1,
        east=0,
        north=45,
        south=44,
    )
    assert client.get(url, params=params).status_code == 401
    assert client.get(url, params=params, headers=HEADERS).status_code == 422
    params.update(east=-1.05)
    assert client.get(url, params=params, headers=HEADERS).status_code == 422


def test_history_requires_api_key_and_positive_ordinal():
    url = "/v2/cadastre/history"
    params = dict(commune="33281", layer="parcelles", edition="2020-01-01", ordinal=1)
    client = TestClient(app)
    assert client.get(url, params=params).status_code == 401
    params["ordinal"] = 0
    assert client.get(url, params=params, headers=HEADERS).status_code == 422
